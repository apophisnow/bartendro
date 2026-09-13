# -*- coding: utf-8 -*-
import json
from sqlalchemy import asc, func
from bartendro import app, db, images
from flask import Flask, request, jsonify
from flask_login import login_required
from werkzeug.exceptions import BadRequest, NotFound
from bartendro.model.drink import Drink
from bartendro.model.ingredient import Ingredient
from bartendro.model.ingredient_group import IngredientGroup
from bartendro.model.ingredient_group_member import IngredientGroupMember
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
            'name': b.name,
            'brand': b.brand or '',
            'desc': b.desc or '',
            'abv': b.abv,
            'type': b.type,
            'image_light': b.image_light or '',
            'image_dark': b.image_dark or '',
            'is_category': bool(b.is_category),
            'parent_id': b.parent_id or 0,
            'substitute_rank': b.substitute_rank or 0,
            'can_substitute': bool(b.can_substitute),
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
    ingredient.type = int(data.get('type', 0))
    if 'image_light' in data:
        ingredient.image_light = data.get('image_light') or ''
    if 'image_dark' in data:
        ingredient.image_dark = data.get('image_dark') or ''

    if 'is_category' in data:
        ingredient.is_category = bool(data['is_category'])
    if 'substitute_rank' in data:
        ingredient.substitute_rank = int(data.get('substitute_rank') or 0)
    if 'can_substitute' in data:
        ingredient.can_substitute = bool(data['can_substitute'])

    if 'parent_id' in data:
        parent_id = int(data.get('parent_id') or 0)
        if parent_id:
            parent = Ingredient.query.get(parent_id)
            if parent is None:
                raise BadRequest("No such category: %d" % parent_id)
            if not parent.is_category:
                raise BadRequest("%s is not a category" % parent.name)
            if ingredient.id and _would_cycle(ingredient, parent):
                raise BadRequest(
                    "%s already sits under %s, so it cannot also contain it"
                    % (parent.name, ingredient.name))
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
        if parent_id is not None:
            parent = by_id.get(parent_id)
            if parent is None:
                raise BadRequest("No such category: %d" % parent_id)
            if not parent.is_category and not row_makes_category(rows, parent_id):
                raise BadRequest("%s is not a category" % parent.name)
        proposed[ingredient.id] = parent_id

    for ingredient, _ in pending:
        seen = set()
        node = proposed.get(ingredient.id)
        while node is not None and node not in seen:
            if node == ingredient.id:
                raise BadRequest(
                    "%s cannot be filed under something already inside it"
                    % ingredient.name)
            seen.add(node)
            node = proposed.get(node)

    # A category that stops being one would strand whatever it holds.
    for ingredient, row in pending:
        if 'is_category' in row and not row['is_category']:
            held = [by_id[i].name for i, p in proposed.items()
                    if p == ingredient.id and i in by_id]
            if held:
                raise BadRequest(
                    "%s still holds %s, so it is still a category"
                    % (ingredient.name, ", ".join(sorted(held))))

    for ingredient, row in pending:
        if 'parent_id' in row:
            ingredient.parent_id = proposed[ingredient.id]
        if 'substitute_rank' in row:
            ingredient.substitute_rank = int(row.get('substitute_rank') or 0)
        if 'can_substitute' in row:
            ingredient.can_substitute = bool(row['can_substitute'])
        if 'is_category' in row:
            ingredient.is_category = bool(row['is_category'])

    db.session.commit()
    _invalidate_menu_cache()
    return json.dumps({"saved": len(pending)}), 200, {'Content-Type': 'application/json'}


def row_makes_category(rows, ingredient_id):
    """True when this same request promotes `ingredient_id` to a category.

    Dropping a bottle onto another bottle promotes the target and files the
    dragged row under it in one gesture; the promotion must count even though
    it has not been written yet.
    """
    for row in rows:
        if int(row.get('id') or 0) == ingredient_id:
            return bool(row.get('is_category'))
    return False


def _invalidate_menu_cache():
    """The menu is cached by availability, which a re-filing can change."""
    try:
        app.mc.delete("top_drinks")
        app.mc.delete("other_drinks")
        app.mc.delete("available_drink_list")
    except Exception:
        pass


# --- substitution classes --------------------------------------------------

@app.route('/ws/ingredient-groups')
@login_required
def ws_ingredient_groups():
    """Every substitution class, with its members in preference order."""
    groups = db.session.query(IngredientGroup).order_by(
        asc(func.lower(IngredientGroup.name))).all()
    return json.dumps([g.json() for g in groups]), 200, \
        {'Content-Type': 'application/json'}


@app.route('/ws/ingredient-groups/save', methods=['POST'])
@login_required
def ws_ingredient_group_save():
    """Create or replace a substitution class.

    Body: {"id": 0, "name": "Bourbon", "abstract_ingredient_id": 65,
           "members": [{"ingredient_id": 68, "sequence": 0}, ...]}

    Members are replaced wholesale rather than merged -- the ordering is the
    point, and a partial update would leave it ambiguous.
    """
    data = request.json or {}
    name = (data.get('name') or '').strip()
    if not name:
        raise BadRequest("A substitution class needs a name")

    abstract = db.session.query(Ingredient).get(data.get('abstract_ingredient_id') or 0)
    if abstract is None:
        raise BadRequest("abstract_ingredient_id must name an ingredient")

    group_id = int(data.get('id') or 0)
    if group_id:
        group = db.session.query(IngredientGroup).get(group_id)
        if group is None:
            raise NotFound("No such substitution class: %d" % group_id)
    else:
        group = IngredientGroup()
        db.session.add(group)

    group.name = name
    group.abstract_ingredient = abstract
    group.abstract_ingredient_id = abstract.id
    db.session.flush()

    for old in list(group.members):
        db.session.delete(old)
    db.session.flush()

    for i, member in enumerate(data.get('members', [])):
        ingredient = db.session.query(Ingredient).get(member.get('ingredient_id') or 0)
        if ingredient is None:
            raise BadRequest("Unknown ingredient: %s" % member.get('ingredient_id'))
        if ingredient.id == abstract.id:
            # The abstract ingredient always satisfies itself; listing it as
            # its own member would just make the ordering confusing.
            continue
        db.session.add(IngredientGroupMember(
            group=group, ingredient=ingredient,
            sequence=int(member.get('sequence', i))))

    db.session.commit()
    return json.dumps(group.json()), 200, {'Content-Type': 'application/json'}


@app.route('/ws/ingredient-groups/<int:group_id>', methods=['DELETE'])
@login_required
def ws_ingredient_group_delete(group_id):
    group = db.session.query(IngredientGroup).get(group_id)
    if group is None:
        raise NotFound("No such substitution class: %d" % group_id)
    for member in list(group.members):
        db.session.delete(member)
    db.session.delete(group)
    db.session.commit()
    return "ok\n"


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
