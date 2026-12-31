# -*- coding: utf-8 -*-
from sqlalchemy import asc, func
from bartendro import app, db, images, naming, preferences
from flask import request
from werkzeug.exceptions import BadRequest, NotFound
from bartendro.model.ingredient import Ingredient, TYPE_GARNISH
from bartendro.model.ingredient_component import IngredientComponent
from typing import List
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.auth import admin_required, staff_required
from bartendro.schema import (Ok, MergeProducts, Ingredient as IngredientOut,
                              IngredientComponent as ComponentOut,
                              SavedId, BulkSaved, BottleLoad, ImageSaved,
                              IngredientDraft, IngredientPlacements,
                              ComponentDrafts)
from time import time

@app.route('/ws/ingredients')
@staff_required
@api.validate(resp=Spec(HTTP_200=List[IngredientOut]))
def ws_ingredient_list():
    retired = preferences.archived()
    ingredients = Ingredient.query.order_by(asc(func.lower(Ingredient.name))).all()
    return [
        IngredientOut(
            id=b.id,
            # Worked out here so no client has to know what a brace means.
            # `name_pattern` is the stored form, and only the editor wants it.
            name=naming.full(b.name),
            short_name=naming.short(b.name),
            name_pattern=b.name,
            brand=b.brand or '',
            desc=b.desc or '',
            abv=b.abv or 0,
            character=b.character or 0,
            type=b.type or 0,
            external=bool(b.external),
            image_light=b.image_light or '',
            image_dark=b.image_dark or '',
            parent_id=b.parent_id or 0,
            substitute_rank=b.substitute_rank or 0,
            can_substitute=bool(b.can_substitute),
            exclude_from_shots=bool(b.exclude_from_shots),
            # An ingredient with a recipe is a mix: made from what is loaded
            # rather than poured from a bottle of its own.
            components=[ComponentOut(**c.json()) for c in b.components],
            bottle_ml=b.bottle_ml or 0,
            bottle_cost=b.bottle_cost or 0,
            bottle_priced_at=b.bottle_priced_at or 0,
            # Divided here so no screen has to decide what a 0 means. The
            # flag is the answer: unpriced and free are not the same thing.
            cost_per_ml=b.cost_per_ml or 0,
            priced=b.cost_per_ml is not None,
        )
        for b in ingredients if b.id not in retired
    ]


@app.route('/ws/ingredients/save', methods=['POST'])
@admin_required
@api.validate(json=IngredientDraft, resp=Spec(HTTP_200=SavedId))
def ws_ingredient_save_json():
    draft = request.context.json
    sent = draft.model_fields_set

    if draft.id:
        ingredient = Ingredient.query.get(draft.id)
        if not ingredient:
            raise NotFound("No such ingredient: %s" % draft.id)
    else:
        ingredient = Ingredient()
        db.session.add(ingredient)

    # brand, desc, abv and character are written whether or not they were sent:
    # a save that names an ingredient without a brand is saying it has none.
    if 'name' in sent:
        ingredient.name = draft.name
    ingredient.brand = draft.brand
    ingredient.desc = draft.desc
    ingredient.abv = draft.abv
    ingredient.character = draft.character
    ingredient.type = draft.type
    if 'external' in sent:
        ingredient.external = draft.external
    # Nothing perches a lime wheel on a glass through a length of tubing. Held
    # here rather than checked wherever it matters, so the stored row is true
    # on its own and no read path needs to know about the exception.
    if ingredient.type == TYPE_GARNISH:
        ingredient.external = True
    if 'image_light' in sent:
        ingredient.image_light = draft.image_light
    if 'image_dark' in sent:
        ingredient.image_dark = draft.image_dark

    # Only when sent, unlike brand and abv above. The dispensers page loads a
    # bottle without touching anything else, and the ingredient editor saves
    # the catalogue without knowing what the current bottle cost.
    if 'bottle_ml' in sent or 'bottle_cost' in sent:
        _price(ingredient, draft.bottle_ml if 'bottle_ml' in sent else None,
               draft.bottle_cost if 'bottle_cost' in sent else None)

    if 'substitute_rank' in sent:
        ingredient.substitute_rank = draft.substitute_rank
    if 'can_substitute' in sent:
        ingredient.can_substitute = draft.can_substitute
    if 'exclude_from_shots' in sent:
        ingredient.exclude_from_shots = draft.exclude_from_shots

    if 'parent_id' in sent:
        parent_id = draft.parent_id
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

    return SavedId(id=ingredient.id)


def _price(ingredient, bottle_ml, bottle_cost):
    """Put a price on the bottle standing on the machine.

    Either figure may be None, meaning leave it as it was -- so the size can
    be corrected without re-entering the price and the other way round.

    Nothing already poured changes. Every pour wrote down what it cost at the
    moment it happened, which is what makes buying the next bottle at a
    different price a thing this can represent at all.
    """

    changed = False
    if bottle_ml is not None and float(bottle_ml) != (ingredient.bottle_ml or 0):
        ingredient.bottle_ml = max(0.0, float(bottle_ml))
        changed = True
    if bottle_cost is not None and float(bottle_cost) != (ingredient.bottle_cost or 0):
        ingredient.bottle_cost = max(0.0, float(bottle_cost))
        changed = True
    if changed:
        ingredient.bottle_priced_at = int(time())


@app.route('/ws/ingredients/<int:ingredient_id>/bottle', methods=['POST'])
@staff_required
@api.validate(json=BottleLoad, resp=Spec(HTTP_200=SavedId))
def ws_ingredient_bottle(ingredient_id):
    """A fresh bottle, at whatever it cost this time.

    Its own address rather than a field on the ordinary save, because the
    ordinary save writes brand, description, abv and character whether or not
    they were sent -- so a dispensers page that only wants to say "this one
    cost 24 now" would have to send the whole catalogue row back to avoid
    blanking it.

    It is also the honest name for what is happening. Drinks already poured
    keep the price they were poured at; this is the price from here on.

    **Staff, where the rest of this file is admin.** What a bottle cost is not
    how the bar is set up, it is what is in it, and the person who knows is
    whoever is holding the bottle with the receipt still in their pocket. It
    is also the only affordance on a pump nobody has described, so leaving it
    admin-only meant staff could stock a machine and never cross from the 2013
    workflow into counting anything -- the door was there and it was locked.

    Only the two figures on the bottle. Everything else about an ingredient --
    its name, its abv, where it sits in the tree -- is still an administrator's,
    which is why this is a separate address rather than a looser gate on the
    save next door.
    """

    ingredient = db.session.get(Ingredient, ingredient_id)
    if ingredient is None:
        raise NotFound("No such ingredient: %d" % ingredient_id)

    body = request.context.json
    sent = body.model_fields_set
    _price(ingredient,
           body.bottle_ml if 'bottle_ml' in sent else None,
           body.bottle_cost if 'bottle_cost' in sent else None)
    db.session.commit()
    return SavedId(id=ingredient.id)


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
@admin_required
@api.validate(json=IngredientPlacements, resp=Spec(HTTP_200=BulkSaved))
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
    by_id = {i.id: i for i in db.session.query(Ingredient).all()}

    pending = []
    for row in request.context.json.root:
        ingredient = by_id.get(row.id)
        if ingredient is None:
            raise BadRequest("Unknown ingredient: %s" % row.id)
        pending.append((ingredient, row))

    # Where everything would sit once the whole gesture lands. Checking each
    # move against the stored tree alone would admit two rows that are each
    # other's new parent, since neither is a loop until the other is written.
    proposed = {i.id: i.parent_id for i in by_id.values()}
    for ingredient, row in pending:
        if 'parent_id' not in row.model_fields_set:
            continue
        parent_id = row.parent_id or None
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
        sent = row.model_fields_set
        if 'parent_id' in sent:
            ingredient.parent_id = proposed[ingredient.id]
        if 'substitute_rank' in sent:
            ingredient.substitute_rank = row.substitute_rank
        if 'can_substitute' in sent:
            ingredient.can_substitute = row.can_substitute

    db.session.commit()
    _invalidate_menu_cache()
    return BulkSaved(saved=len(pending))


def _invalidate_menu_cache():
    """The menu is cached by availability, which a re-filing can change."""
    try:
        app.mc.delete("top_drinks")
        app.mc.delete("other_drinks")
        app.mc.delete("available_drink_list")
    except Exception:
        pass


@app.route('/ws/ingredient/<int:ingredient_id>/image', methods=["POST"])
@admin_required
@api.validate(resp=Spec(HTTP_200=ImageSaved))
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
                                 request.files.get('file'),
                                 original=request.files.get('original'))
    if mode == 'dark':
        ingredient.image_dark = url
    else:
        ingredient.image_light = url
    db.session.commit()

    return ImageSaved(url=url)


@app.route('/ws/ingredient/<int:ingredient_id>/image', methods=["DELETE"])
@admin_required
@api.validate(resp=Spec(HTTP_200=Ok))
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
    return Ok()


@app.route('/ws/ingredients/<int:ingredient_id>/components', methods=['POST'])
@admin_required
@api.validate(json=ComponentDrafts, resp=Spec(HTTP_200=List[ComponentOut]))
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

    seen = set()
    wanted = []
    for index, row in enumerate(request.context.json.root):
        component = db.session.get(Ingredient, row.component_id)
        if component is None:
            raise BadRequest("No such ingredient: %s" % row.component_id)
        if row.component_id in seen:
            raise BadRequest("%s is listed twice" % naming.full(component.name))
        seen.add(row.component_id)

        if row.parts <= 0:
            raise BadRequest("%s needs a share bigger than nothing" % naming.full(component.name))
        if _would_loop(ingredient_id, row.component_id):
            raise BadRequest(
                "%s is made from %s, so it cannot go into it"
                % (naming.full(component.name), naming.full(ingredient.name)))
        # share_mode is a Literal on the model, so an unknown one never arrives.
        wanted.append((row.component_id, row.parts, row.share_group, index,
                       row.share_mode))

    for old in list(ingredient.components):
        db.session.delete(old)
    db.session.flush()

    for component_id, parts, share_group, sequence, mode in wanted:
        db.session.add(IngredientComponent(
            ingredient_id, component_id, parts, share_group, sequence, mode))

    db.session.commit()
    _invalidate_menu_cache()

    db.session.refresh(ingredient)
    return [ComponentOut(**c.json()) for c in ingredient.components]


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


@app.route('/ws/ingredients/merge', methods=['POST'])
@admin_required
@api.validate(json=MergeProducts, resp=Spec(HTTP_200=Ok))
def merge_products():
    """Retire a duplicate without rewriting the identity of historical pours."""
    import json
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.vessel import Vessel
    from bartendro.model.drink_ingredient import DrinkIngredient
    from bartendro.model.option import Option
    change = request.context.json
    a, b = change.source, change.target
    source, target = (db.session.get(Ingredient, k) for k in (a, b))
    if not source or not target or a == b or preferences.archived().intersection((a, b)):
        raise BadRequest('Choose two active products')
    if any(getattr(source, k) != getattr(target, k) for k in ('type', 'abv', 'external')):
        raise BadRequest('Product type, strength and hand delivery must match')
    if (source.children or source.components or target.components or
            IngredientComponent.query.filter_by(component_id=a).first() or
            Dispenser.query.filter_by(ingredient_id=a).first() or
            Vessel.query.filter_by(ingredient_id=a).first()):
        raise BadRequest('Detach stock, child products and blend references before merging')
    involved = {r.drink_id for r in DrinkIngredient.query.filter_by(ingredient_id=a)}
    if DrinkIngredient.query.filter(DrinkIngredient.ingredient_id == b,
                                    DrinkIngredient.drink_id.in_(involved)).first():
        raise BadRequest('A recipe already uses both products')
    for key, rules in preferences.policies().items():
        if any(str(a) == k or rule.get('preferred') == a or a in rule.get('alternatives', []) or a in rule.get('guest_alternatives', [])
               or (key in {preferences.PREFIX + str(i) for i in involved} and str(b) == k)
               for k, rule in rules.items()):
            raise BadRequest('Review recipe preferences before merging')
    DrinkIngredient.query.filter_by(ingredient_id=a).update({'ingredient_id': b})
    source.parent_id = None
    source.can_substitute = False
    row = Option.query.filter_by(key='merged_products').first() or Option('merged_products', '{}')
    row.value = json.dumps({**json.loads(row.value), str(a): b})
    db.session.add(row)
    db.session.commit()
    _invalidate_menu_cache()
    return Ok()
