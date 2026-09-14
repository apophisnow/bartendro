# -*- coding: utf-8 -*-
import json
from sqlalchemy import asc, func
from bartendro import app, db, images, naming
from flask import Flask, request, jsonify
from flask_login import login_required
from werkzeug.exceptions import BadRequest, NotFound
from bartendro.model.drink import Drink
from bartendro.model.ingredient import Ingredient, CHARACTER_GARNISH
from bartendro.model.ingredient_component import IngredientComponent, SHARE_AND, SHARE_MODES
from bartendro.form.ingredient import IngredientForm

@app.route('/ws/ingredients/match/<str>')
def ws_ingredient(request, str):
    str = str + "%%"
    ingredients = db.session.query("id", "name").from_statement("SELECT id, name FROM ingredient WHERE name LIKE :s").params(s=str).all()
    return jsonify(ingredients)


@app.route('/ws/ingredients')
@login_required
def ws_ingredient_list():
    ingredients = Ingredient.query.order_by(asc(func.lower(Ingredient.name))).all()
    result = []
    for b in ingredients:
        result.append({
            'id': b.id,
            # Worked out here so no client has to know what a brace means.
            # `name_pattern` is the stored form, and only the editor wants it.
            'name': naming.full(b.name),
            'short_name': naming.short(b.name),
            'name_pattern': b.name,
            'brand': b.brand or '',
            'desc': b.desc or '',
            'abv': b.abv,
            'character': b.character,
            'external': bool(b.external),
            'image_light': b.image_light or '',
            'image_dark': b.image_dark or '',
            'parent_id': b.parent_id or 0,
            'substitute_rank': b.substitute_rank or 0,
            'can_substitute': bool(b.can_substitute),
            # An ingredient with a recipe is a mix: made from what is loaded
            # rather than poured from a bottle of its own.
            'components': [c.json() for c in b.components],
        })
    return json.dumps(result), 200, {'Content-Type': 'application/json'}


@app.route('/ws/ingredients/save', methods=['POST'])
@login_required
def ws_ingredient_save_json():
    data = request.json
    ingredient_id = data.get('id', 0)
    if ingredient_id:
        ingredient = Ingredient.query.get(ingredient_id)
        if not ingredient:
            return json.dumps({"error": "Ingredient not found"}), 404, {'Content-Type': 'application/json'}
    else:
        ingredient = Ingredient()
        db.session.add(ingredient)

    ingredient.name = data.get('name', ingredient.name)
    ingredient.brand = data.get('brand', '')
    ingredient.desc = data.get('desc', '')
    ingredient.abv = int(data.get('abv', 0))
    ingredient.character = int(data.get('character', 0))
    if 'external' in data:
        ingredient.external = bool(data['external'])
    # Nothing perches a lime wheel on a glass through a length of tubing. Held
    # here rather than checked wherever it matters, so the stored row is true
    # on its own and no read path needs to know about the exception.
    if ingredient.character == CHARACTER_GARNISH:
        ingredient.external = True
    if 'image_light' in data:
        ingredient.image_light = data.get('image_light') or ''
    if 'image_dark' in data:
        ingredient.image_dark = data.get('image_dark') or ''

    if 'substitute_rank' in data:
        ingredient.substitute_rank = int(data.get('substitute_rank') or 0)
    if 'can_substitute' in data:
        ingredient.can_substitute = bool(data['can_substitute'])

    if 'parent_id' in data:
        parent_id = int(data.get('parent_id') or 0)
        if parent_id:
            parent = Ingredient.query.get(parent_id)
            if parent is None:
                raise BadRequest("No such ingredient: %d" % parent_id)
            if ingredient.id and _would_cycle(ingredient, parent):
                raise BadRequest(
                    "%s already sits under %s, so it cannot also contain it"
                    % (naming.full(parent.name), naming.full(ingredient.name)))
            ingredient.parent_id = parent_id
        else:
            ingredient.parent_id = None

    db.session.commit()
    _invalidate_menu_cache()

    return json.dumps({"id": ingredient.id}), 200, {'Content-Type': 'application/json'}


def _would_cycle(ingredient, parent):
    """Would filing `ingredient` under `parent` make a loop.

    Walks up from the proposed parent looking for the ingredient itself. A
    cycle here would hang the resolver, so it is refused at the point someone
    could create it rather than defended against forever afterwards.
    """

    seen = set()
    node = parent
    while node is not None and node.id not in seen:
        if node.id == ingredient.id:
            return True
        seen.add(node.id)
        node = node.parent
    return False


@app.route('/ws/ingredients/bulk', methods=['POST'])
@login_required
def ws_ingredient_bulk_save():
    """Re-file and reorder several ingredients in one write.

    Body: [{"id": 70, "parent_id": 64, "substitute_rank": 0}, ...]

    One drag in the tree moves a row and renumbers whichever siblings it landed
    among, so a single gesture is several rows changing at once. Sent one at a
    time they would pass through states where two siblings share a rank, and a
    page that died midway would leave the tree permanently in one of them.

    Only structure is written here -- names and pictures go through the usual
    save. A field absent from an entry is left as it was.
    """
    rows = request.json
    if not isinstance(rows, list):
        raise BadRequest("Expected a list of ingredients")

    by_id = {i.id: i for i in db.session.query(Ingredient).all()}

    pending = []
    for row in rows:
        ingredient = by_id.get(int(row.get('id') or 0))
        if ingredient is None:
            raise BadRequest("Unknown ingredient: %s" % row.get('id'))
        pending.append((ingredient, row))

    # Where everything would sit once the whole gesture lands. Checking each
    # move against the stored tree alone would admit two rows that are each
    # other's new parent, since neither is a loop until the other is written.
    proposed = {i.id: i.parent_id for i in by_id.values()}
    for ingredient, row in pending:
        if 'parent_id' not in row:
            continue
        parent_id = int(row.get('parent_id') or 0) or None
        if parent_id is not None and parent_id not in by_id:
            raise BadRequest("No such ingredient: %d" % parent_id)
        proposed[ingredient.id] = parent_id

    for ingredient, _ in pending:
        seen = set()
        node = proposed.get(ingredient.id)
        while node is not None and node not in seen:
            if node == ingredient.id:
                raise BadRequest(
                    "%s cannot be filed under something already inside it"
                    % naming.full(ingredient.name))
            seen.add(node)
            node = proposed.get(node)

    for ingredient, row in pending:
        if 'parent_id' in row:
            ingredient.parent_id = proposed[ingredient.id]
        if 'substitute_rank' in row:
            ingredient.substitute_rank = int(row.get('substitute_rank') or 0)
        if 'can_substitute' in row:
            ingredient.can_substitute = bool(row['can_substitute'])

    db.session.commit()
    _invalidate_menu_cache()
    return json.dumps({"saved": len(pending)}), 200, {'Content-Type': 'application/json'}


def _invalidate_menu_cache():
    """The menu is cached by availability, which a re-filing can change."""
    try:
        app.mc.delete("top_drinks")
        app.mc.delete("other_drinks")
        app.mc.delete("available_drink_list")
    except Exception:
        pass


@app.route('/ws/ingredient/<int:ingredient_id>/image', methods=["POST"])
@login_required
def ws_ingredient_image_upload(ingredient_id):
    """Attach a picture to an ingredient for one theme."""
    ingredient = db.session.query(Ingredient).get(ingredient_id)
    if ingredient is None:
        raise NotFound("No such ingredient: %d" % ingredient_id)

    mode = request.form.get('mode', 'light')
    source_url = request.form.get('url')
    if source_url:
        url = images.save_from_url('ingredients', ingredient_id, mode,
                                   source_url)
    else:
        url = images.save_upload('ingredients', ingredient_id, mode,
                                 request.files.get('file'))
    if mode == 'dark':
        ingredient.image_dark = url
    else:
        ingredient.image_light = url
    db.session.commit()

    return json.dumps({'url': url}), 200, {'Content-Type': 'application/json'}


@app.route('/ws/ingredient/<int:ingredient_id>/image', methods=["DELETE"])
@login_required
def ws_ingredient_image_delete(ingredient_id):
    ingredient = db.session.query(Ingredient).get(ingredient_id)
    if ingredient is None:
        raise NotFound("No such ingredient: %d" % ingredient_id)

    mode = request.args.get('mode', 'light')
    if mode == 'dark':
        images.remove_upload(ingredient.image_dark)
        ingredient.image_dark = ''
    else:
        images.remove_upload(ingredient.image_light)
        ingredient.image_light = ''
    db.session.commit()
    return "ok\n"


@app.route('/ws/ingredients/<int:ingredient_id>/components', methods=['POST'])
@login_required
def ws_ingredient_components(ingredient_id):
    """What an ingredient is made of, replaced wholesale.

    Body: [{"component_id": 12, "parts": 2, "share_group": 0}, ...]

    Rows sharing a group are related, and share_mode says how: "and" needs all
    of them, "or" takes the first one loaded, "and_or" divides the share
    between whichever are there.

    Replaced rather than merged because the proportions only mean anything
    together -- a partial update would leave a recipe that was never written.
    An empty list makes it an ordinary ingredient again.
    """
    ingredient = db.session.get(Ingredient, ingredient_id)
    if ingredient is None:
        raise NotFound("No such ingredient: %d" % ingredient_id)

    rows = request.json
    if not isinstance(rows, list):
        raise BadRequest("Expected a list of components")

    seen = set()
    wanted = []
    for index, row in enumerate(rows):
        component_id = int(row.get('component_id') or 0)
        component = db.session.get(Ingredient, component_id)
        if component is None:
            raise BadRequest("No such ingredient: %s" % row.get('component_id'))
        if component_id in seen:
            raise BadRequest("%s is listed twice" % naming.full(component.name))
        seen.add(component_id)

        parts = float(row.get('parts', 1) or 0)
        if parts <= 0:
            raise BadRequest("%s needs a share bigger than nothing" % naming.full(component.name))
        if _would_loop(ingredient_id, component_id):
            raise BadRequest(
                "%s is made from %s, so it cannot go into it"
                % (naming.full(component.name), naming.full(ingredient.name)))
        mode = row.get('share_mode') or SHARE_AND
        if mode not in SHARE_MODES:
            raise BadRequest("share_mode must be one of: %s" % ", ".join(SHARE_MODES))
        wanted.append((component_id, parts, int(row.get('share_group') or 0), index, mode))

    for old in list(ingredient.components):
        db.session.delete(old)
    db.session.flush()

    for component_id, parts, share_group, sequence, mode in wanted:
        db.session.add(IngredientComponent(
            ingredient_id, component_id, parts, share_group, sequence, mode))

    db.session.commit()
    _invalidate_menu_cache()

    db.session.refresh(ingredient)
    return json.dumps([c.json() for c in ingredient.components]), \
        200, {'Content-Type': 'application/json'}


def _would_loop(ingredient_id, component_id, seen=None):
    """Would making `ingredient_id` out of `component_id` eat itself.

    Refused at the point someone could write it. The resolver guards against a
    loop as well, but a recipe that quietly makes nothing is a worse answer
    than being told why it cannot be saved.
    """
    if component_id == ingredient_id:
        return True

    seen = seen if seen is not None else set()
    if component_id in seen:
        return False
    seen.add(component_id)

    component = db.session.get(Ingredient, component_id)
    if component is None:
        return False
    return any(_would_loop(ingredient_id, c.component_id, seen)
               for c in component.components)
