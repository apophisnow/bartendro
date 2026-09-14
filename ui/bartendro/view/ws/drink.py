# -*- coding: utf-8 -*-
"""Drink and recipe web services, backed by the database."""

import json
import os
from time import time

from flask import request
from flask_login import login_required, current_user
from werkzeug.exceptions import (ServiceUnavailable, BadRequest,
                                 InternalServerError, NotFound, Unauthorized)

from bartendro import app, db, images, mixer, naming
from bartendro.model import units
from bartendro.model.dispenser import Dispenser
from bartendro.model.drink import Drink
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.drink_log import DrinkLog
from typing import List
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.schema import (Ok, Outcome, Poured, Deleted, BulkUpdated,
                              Unfiled, Arranged, ImageSaved,
                              Drink as DrinkOut, DrinkStyle as StyleOut)
from bartendro.model.drink_name import DrinkName
from bartendro.model.drink_step import DrinkStep
from bartendro.model.drink_style import DrinkStyle
from bartendro.model.ingredient import (
    Ingredient, CHARACTER_ALCOHOL, CHARACTER_TART, CHARACTER_SWEET,
    CHARACTER_BITTER, CHARACTER_GARNISH)
from bartendro.mixer import LEVEL_OUT
from bartendro import substitution, composition

# Who delivers a given ingredient for this drink, on this machine, right now.
ROLE_MACHINE = 'machine'
ROLE_HAND = 'hand'
ROLE_MISSING = 'missing'

CHARACTER_NAMES = {
    CHARACTER_ALCOHOL: 'alcohol',
    CHARACTER_TART: 'tart',
    CHARACTER_SWEET: 'sweet',
    CHARACTER_BITTER: 'bitter',
    CHARACTER_GARNISH: 'garnish',
}


# --- shared helpers --------------------------------------------------------

def _is_loaded_but_empty(ingredient):
    """True when the ingredient is plumbed in but nothing holding it can pour.

    Counts what is filed under it too, so a category whose bottles have all run
    dry reports the same way as a single empty bottle.
    """
    wanted = {ingredient.id}
    wanted.update(i.id for i in substitution.candidates(ingredient))

    held = (db.session.query(Dispenser)
            .filter(Dispenser.ingredient_id.in_(wanted)).all())
    return bool(held) and not any(_pourable(d) for d in held)


def _pourable(dispenser):
    """Whether this dispenser has anything left to give."""
    # Tolerates options not being loaded: a startup failure should show as the
    # startup error it is, not as an AttributeError from the menu.
    if not getattr(getattr(app, 'options', None), 'use_liquid_level_sensors', False):
        return True
    return dispenser.level_state != LEVEL_OUT


def _has_pump(index):
    """Whether the chain answers at this position. Assumes yes if it cannot say."""
    driver = getattr(app, 'driver', None)
    if driver is None or not hasattr(driver, 'has_dispenser'):
        return True
    try:
        return driver.has_dispenser(index)
    except Exception:
        return True


def _dispenser_map():
    """ingredient_id -> a dispenser holding it, empty ones excluded.

    Only membership is read: which pump actually runs is the mixer's decision,
    made again at pour time from the levels as they are then.

    Two things it has to get right. Several dispensers may hold the same
    bottle, and the one that answers must be one that can pour -- an empty
    spare must not make the ingredient look unavailable. And an ingredient
    whose only bottle is empty must be absent entirely, so a recipe naming a
    category falls through to whatever else is loaded beneath it instead of
    stopping at the empty exact match.
    """
    out = {}
    for i, dispenser in enumerate(db.session.query(Dispenser).order_by(Dispenser.id).all()):
        # A bottle sitting on an unplugged pump is not loaded. Offering it
        # would put a drink on the menu that the pour then refuses, which is
        # worse than never offering it.
        if not _has_pump(i):
            continue
        if not _pourable(dispenser):
            continue
        out.setdefault(dispenser.ingredient_id, dispenser)
    return out


def _pour_counts():
    rows = (db.session.query(DrinkLog.drink_id, db.func.count(DrinkLog.id))
            .group_by(DrinkLog.drink_id).all())
    return {drink_id: count for drink_id, count in rows}


def _line_json(line, total_ml, total_parts, dispensers):
    """One recipe line, with who delivers it resolved for this machine.

    Three roles, because the UI has to tell them apart: the pump delivers it,
    a person delivers it as the recipe always intended, or nobody can deliver
    it and the drink cannot be made. Collapsing the last two -- as reporting
    only "not dispensed" does -- makes a missing bottle look like a garnish.
    """
    ml = line.volume_ml(total_ml=total_ml, total_parts=total_parts)
    # The mixer skips external ingredients outright, whatever the line says, so
    # reporting one as pumpable would have the editor calling a drink
    # unmakeable while the menu was still offering it.
    external = bool(line.ingredient.external)
    # A plan rather than a single answer, because an ingredient can be made
    # from others: one recipe line becomes several pours in proportion.
    plan = composition.plan(line.ingredient, dispensers, ml or 0) \
        if line.is_dispensable and not external else None
    dispensed = plan is not None
    made = dispensed and len(plan) > 1
    poured = plan[0][0] if dispensed else None
    substituted = dispensed and not made and poured.id != line.ingredient_id

    if external or not line.is_dispensable:
        # A garnish, a dash, or something that was never going through a pump:
        # always a person's job, never a shortfall.
        role = ROLE_HAND
    elif dispensed:
        role = ROLE_MACHINE
    elif ml is not None and ml < units.MIN_BLOCKING_ML:
        # Too little to be worth blocking a drink over; ask for it by hand.
        role = ROLE_HAND
    else:
        role = ROLE_MISSING

    return {
        'ingredient_id': line.ingredient_id,
        'name': naming.full(line.ingredient.name),
        # The same name with the optional words dropped, for anywhere a label
        # has to be short.
        'short_name': naming.short(line.ingredient.name),
        # What the machine will actually pour, when it differs from what the
        # recipe asked for.
        'poured_as': ({'ingredient_id': poured.id, 'name': naming.full(poured.name),
                       'short_name': naming.short(poured.name)}
                      if substituted else None),
        # What it is being made from, when nothing on the shelf is it. Sent
        # separately from poured_as: standing in for something and being built
        # out of several things are different facts about a drink.
        'made_from': ([{'ingredient_id': i.id, 'name': naming.full(i.name),
                        'short_name': naming.short(i.name), 'ml': round(v, 2),
                        'led_color': _pump_colour(i, dispensers)}
                       for i, v in plan] if made else None),
        # The colour of the pump that will turn, so a badge on the menu and a
        # glow at the back of the machine are recognisably the same thing.
        'led_color': _pump_colour(poured, dispensers) if dispensed else '',
        'abv': _plan_abv(plan, ml) if dispensed else (line.ingredient.abv or 0),
        # What it tastes of, and whether anyone pumps it: two questions, and
        # an egg white that is also a spirit has to be able to answer both.
        'character': CHARACTER_NAMES.get(line.ingredient.character, 'unknown'),
        'external': external,
        'value': line.value,
        'unit': units.UNIT_NAMES.get(line.unit, 'parts'),
        'amount': units.format_amount(line.value, line.unit),
        'ml': round(ml, 2) if ml is not None else None,
        'role': role,
        'dispensed': role == ROLE_MACHINE,
        'manual': role != ROLE_MACHINE,
        'step_id': line.step_id,
        # The old payload called every amount `parts`; kept so existing
        # callers keep working while they move to `value` and `unit`.
        'parts': line.value,
    }


def _drink_json(drink, dispensers, pour_counts):
    # A recipe's own serving size wins: a Negroni and a highball are not the
    # same drink and should not pour the same amount. The option is only the
    # fallback for a recipe that never had one set.
    serving_ml = drink.sugg_size or int(getattr(app.options, 'drink_size', 0) or 0) or 120

    # Absolute amounts answer for themselves; parts divide up whatever volume
    # is left. Letting parts claim the whole serving would double-count, so a
    # recipe mixing "2 oz whiskey" with "1 part syrup" would report a drink
    # substantially larger than its serving size.
    absolute_ml = 0.0
    total_parts = 0.0
    for line in drink.ingredients:
        ml = units.to_ml(line.value, line.unit)
        if ml is not None:
            absolute_ml += ml
        elif line.unit == units.UNIT_PARTS:
            total_parts += line.value

    total_ml = max(0.0, serving_ml - absolute_ml)

    lines, blockers = [], []
    for line in drink.ingredients:
        payload = _line_json(line, total_ml, total_parts, dispensers)
        lines.append(payload)
        if payload['role'] == ROLE_MISSING:
            blockers.append(naming.full(line.ingredient.name))

    return {
        'id': drink.id,
        'name': drink.name.name,
        'desc': drink.desc or '',
        # The name is what a menu prints; the id and rank are what an editor
        # drags around. Sending all three keeps the customer screen from
        # needing to know styles are rows now.
        'style': drink.style.name if drink.style else '',
        'style_id': drink.style_id or 0,
        'style_rank': (drink.style.sort_order or 0) if drink.style else 0,
        'sort_order': drink.sort_order or 0,
        # Can it be poured right now, given what is loaded.
        'available': not blockers,
        # Is it on the menu at all -- an editorial choice, not a fact about
        # the hardware. Admin screens need to see and set this.
        'on_menu': bool(drink.available),
        'unavailable_because': blockers,
        'sugg_size': serving_ml,
        'pour_count': pour_counts.get(drink.id, 0),
        'image_light': drink.image_light or '',
        'image_dark': drink.image_dark or '',
        'ingredients': lines,
        'steps': [s.json() for s in drink.steps],
    }


def _pump_colour(ingredient, dispensers):
    """What colour the pump holding this is set to, or blank for none."""
    dispenser = dispensers.get(ingredient.id) if ingredient is not None else None
    return (dispenser.led_color or '') if dispenser is not None else ''


def _shared_ml(plan, total_ml):
    """Split a plan into amounts the pumps can actually deliver.

    A pump turns in ticks, not millilitres -- about 2.8 of them to the
    millilitre -- so a tick is the smallest thing the machine can be asked for
    and the right unit to be accurate to. Rounding a split to whole millilitres
    would throw away two thirds of the resolution the hardware has.

    Shared out in ticks, then: each part floored, and the ticks left over given
    to whichever parts were cut hardest, so the pieces still add up to what was
    asked for. 30 ml of sweet and sour is 15 plus 7.5 plus 7.5, and three
    separate roundings would make 31.
    """
    # Nothing to share out, nothing to restate: one pour gets the amount that
    # was asked for, and the mixer rounds it to the same tick either way.
    if len(plan) == 1:
        return [(plan[0][0], float(total_ml))]

    per_ml = mixer.TICKS_PER_ML
    target = int(round(total_ml * per_ml))
    ticks = [[part, int(value * per_ml)] for part, value in plan]
    short = target - sum(count for _, count in ticks)

    if short > 0:
        cut_hardest = sorted(
            range(len(plan)),
            key=lambda k: (plan[k][1] * per_ml) - int(plan[k][1] * per_ml),
            reverse=True)
        for index in cut_hardest[:short]:
            ticks[index][1] += 1

    return [(part, count / per_ml) for part, count in ticks if count > 0]


def _plan_abv(plan, ml):
    """The strength of what will actually be poured.

    A mix is only as strong as its parts in the proportions they go in, so
    sweet and sour made from syrup and juice is nothing at all -- reporting
    the mix's own stored abv would describe a bottle nobody owns.
    """
    total = sum(v for _, v in plan)
    if total <= 0:
        return 0
    return int(round(sum((i.abv or 0) * v for i, v in plan) / total))


def _all_drinks(include_off_menu=False):
    """Every drink, in menu order: section, then position, then name.

    An outer join so a drink with no section still comes back -- unfiled is a
    normal state, not a broken one, and a menu that silently dropped those
    would be missing drinks nobody could find a reason for.
    """
    query = (db.session.query(Drink)
             .join(DrinkName, Drink.name_id == DrinkName.id)
             .outerjoin(DrinkStyle, Drink.style_id == DrinkStyle.id))
    if not include_off_menu:
        query = query.filter(Drink.available == True)  # noqa: E712
    return query.order_by(
        # Unfiled drinks sort after every section rather than before them,
        # which is where the menu has always shown them.
        (Drink.style_id == None),  # noqa: E711
        DrinkStyle.sort_order,
        Drink.sort_order,
        db.func.lower(DrinkName.name),
    ).all()


# --- endpoints -------------------------------------------------------------

@app.route('/ws/drinks')
@api.validate(resp=Spec(HTTP_200=List[DrinkOut]))
def ws_drinks_list():
    """Drinks on the menu, with pourability resolved against the hardware.

    `?all=1` includes recipes taken off the menu, which the admin screens need
    in order to put them back. That is not the public menu, so it needs a login.
    """
    include_off_menu = request.args.get('all') in ('1', 'true', 'yes')
    if include_off_menu and not current_user.is_authenticated:
        raise Unauthorized("Log in to list recipes that are off the menu")

    dispensers = _dispenser_map()
    counts = _pour_counts()
    drinks = _all_drinks(include_off_menu=include_off_menu)
    return [DrinkOut(**_drink_json(d, dispensers, counts)) for d in drinks]


@app.route('/ws/drink/<int:drink_id>/pour', methods=["POST"])
@api.validate(resp=Spec(HTTP_200=Poured))
def ws_drink_pour(drink_id):
    """Pour a drink.

    Body: {"volumes": {"<ingredient_id>": ml, ...}}. Ingredient names are still
    accepted as keys so older clients keep working, but ids are preferred --
    a name stops matching the moment someone renames an ingredient.
    """
    if app.options.must_login_to_dispense and not current_user.is_authenticated:
        raise Unauthorized("Log in to pour")

    data = request.json
    if not data or 'volumes' not in data:
        raise BadRequest("Missing volumes in request body")

    by_id = {i.id: i for i in db.session.query(Ingredient).all()}
    # Matched on the readable form as well as the stored one, so a client
    # sending "Lemon Juice" finds an ingredient stored as "Lemon {Juice}".
    by_name = {}
    for i in by_id.values():
        for spelling in (i.name, naming.full(i.name), naming.short(i.name)):
            by_name.setdefault((spelling or '').lower().strip(), i)
    dispensers = _dispenser_map()

    recipe = {}
    total_ml = 0
    for key, ml in data['volumes'].items():
        ml = int(ml)
        if ml <= 0:
            continue

        ingredient = None
        try:
            ingredient = by_id.get(int(key))
        except (TypeError, ValueError):
            ingredient = by_name.get(str(key).lower().strip())
        if ingredient is None:
            raise BadRequest("Unknown ingredient: %s" % key)
        plan = composition.plan(ingredient, dispensers, ml)
        if plan is None:
            # Empty and absent are different problems with different fixes --
            # one wants a new bottle, the other wants the plumbing changed.
            raise BadRequest("%s: %s" % (
                "every bottle of it is empty" if _is_loaded_but_empty(ingredient)
                else "not loaded", naming.full(ingredient.name)))

        for part, amount in _shared_ml(plan, ml):
            recipe[part.id] = recipe.get(part.id, 0) + amount
        total_ml += ml

    if not recipe:
        raise BadRequest("Nothing to pour")

    # A batch is a deliberate request for a lot of liquid, so it is exempt from
    # the everyday ceiling. It is still bounded by mixer.MAX_DISPENSE, which is
    # there to stop a corrupt recipe emptying a bottle.
    if not data.get('batch'):
        limit = int(getattr(app.options, 'max_ingredient_ml', 0) or 0)
        if limit > 0:
            for ingredient_id, ml in recipe.items():
                if ml > limit:
                    raise BadRequest(
                        "That is %d ml of one ingredient; a single drink is "
                        "limited to %d ml. Use a batch pour for more."
                        % (ml, limit))

    # Handed over so the machine's own log names what it poured. The record
    # is written here, once, and only after the pour actually happened.
    poured = db.session.get(Drink, drink_id) if drink_id > 0 else None

    try:
        app.mixer.make_drink(poured, recipe)
    except mixer.BartendroCantPourError as err:
        raise BadRequest(err)
    except mixer.BartendroBrokenError as err:
        raise InternalServerError(err)
    except mixer.BartendroBusyError as err:
        raise ServiceUnavailable(err)

    if poured:
        # What was asked for, not what the pumps were told: a mix is split
        # between its parts, and the drink is still one drink of that size.
        db.session.add(DrinkLog(poured.id, int(time()), total_ml))
        db.session.commit()

    return Poured(ml=total_ml)


@app.route('/ws/drink/<int:drink_id>')
@api.validate(resp=Spec(HTTP_200=Poured))
def ws_drink_legacy(drink_id):
    """Original query-string pour, kept for the legacy Jinja UI."""
    if app.options.must_login_to_dispense and not current_user.is_authenticated:
        raise Unauthorized("Log in to pour")

    recipe = {}
    for arg in request.args:
        recipe[int(arg[5:])] = int(request.args.get(arg))

    try:
        app.mixer.make_drink(db.session.get(Drink, drink_id), recipe)
    except mixer.BartendroCantPourError as err:
        raise BadRequest(err)
    except mixer.BartendroBrokenError as err:
        raise InternalServerError(err)
    except mixer.BartendroBusyError as err:
        raise ServiceUnavailable(err)

    return Poured(ml=sum(recipe.values()))


@app.route('/ws/shots/<int:ingredient_id>')
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_shots(ingredient_id):
    if app.options.must_login_to_dispense and not current_user.is_authenticated:
        raise Unauthorized("Log in to pour")

    dispenser = (db.session.query(Dispenser)
                 .filter(Dispenser.ingredient_id == ingredient_id).first())
    if not dispenser:
        return Outcome(ok=False, message="Nothing on the machine holds that.")

    try:
        app.mixer.dispense_shot(dispenser, app.options.shot_size)
    except mixer.BartendroCantPourError as err:
        raise BadRequest(err)
    except mixer.BartendroBrokenError as err:
        raise InternalServerError(err)
    except mixer.BartendroBusyError as err:
        raise ServiceUnavailable(err)

    return Outcome(ok=True)


def _serving_size(data):
    """How much one serving of this recipe makes.

    A recipe written in real amounts already says how big it is: two ounces of
    gin and one of vermouth is a three ounce drink, and asking for a serving
    size on top of that invites the two to disagree. So when every line is an
    absolute amount, the size is their sum.

    Parts are a ratio and mean nothing on their own -- 5:3:3:2 is the same
    recipe at any volume -- so those recipes do need a size, and use whatever
    the editor sent, falling back to the house default.
    """

    lines = data.get('ingredients') or []
    absolute_ml = 0.0
    has_parts = False

    for item in lines:
        unit = units.by_name(item.get('unit'))
        if unit == units.UNIT_PARTS:
            has_parts = True
            continue
        ml = units.to_ml(float(item.get('value') or 0), unit)
        if ml:
            absolute_ml += ml

    if not has_parts and absolute_ml > 0:
        return int(round(absolute_ml))

    return (int(data.get('sugg_size') or 0)
            or int(getattr(app.options, 'drink_size', 0) or 0)
            or 120)


def _style_id(data):
    """The style a payload names, by id or by name, creating it if need be.

    Accepts a name so a recipe can be imported, or typed, without anyone
    looking up an id first -- matched case-insensitively, because "Classic"
    and "classic" being two sections of the same menu is what this replaced.
    """
    if 'style_id' in data:
        style_id = int(data.get('style_id') or 0)
        if not style_id:
            return None
        if db.session.get(DrinkStyle, style_id) is None:
            raise BadRequest("No such style: %d" % style_id)
        return style_id

    name = (data.get('style') or '').strip()
    if not name:
        return None

    existing = (db.session.query(DrinkStyle)
                .filter(db.func.lower(DrinkStyle.name) == name.lower()).first())
    if existing:
        return existing.id

    last = db.session.query(db.func.max(DrinkStyle.sort_order)).scalar()
    style = DrinkStyle(name, (last or 0) + 1)
    db.session.add(style)
    db.session.flush()
    return style.id


def _apply_recipe(drink, data, catalogue):
    """Write a recipe payload onto a Drink, replacing its lines and steps."""
    drink.name.name = data['name']
    drink.name.sortname = data['name'].lower()
    drink.desc = data.get('desc', '')
    drink.style_id = _style_id(data)
    drink.sugg_size = _serving_size(data)
    drink.available = bool(data.get('available', True))
    drink.image_light = data.get('image_light', '')
    drink.image_dark = data.get('image_dark', '')

    for old in list(drink.steps):
        db.session.delete(old)
    for old in list(drink.ingredients):
        db.session.delete(old)
    db.session.flush()

    steps = []
    for i, step in enumerate(data.get('steps', [])):
        text = step.get('text', '') if isinstance(step, dict) else str(step)
        if not text.strip():
            continue
        row = DrinkStep(drink=drink, seq=i + 1, text=text)
        db.session.add(row)
        steps.append(row)
    db.session.flush()

    for item in data.get('ingredients', []):
        ingredient = catalogue.get(item.get('ingredient_id'))
        if ingredient is None:
            raise BadRequest("Unknown ingredient: %s" % item.get('name', item.get('ingredient_id')))

        unit = units.by_name(item.get('unit'))

        step_index = item.get('step')
        step = steps[step_index] if (isinstance(step_index, int)
                                     and 0 <= step_index < len(steps)) else None

        db.session.add(DrinkIngredient(
            drink=drink, ingredient=ingredient,
            value=float(item.get('value', item.get('parts', 1))),
            unit=unit, step=step, manual=bool(item.get('manual', False))))


@app.route('/ws/recipe/save', methods=["POST"])
@login_required
@api.validate(resp=Spec(HTTP_200=DrinkOut))
def ws_recipe_save():
    data = request.json
    if not data or not data.get('name', '').strip():
        raise BadRequest("A recipe needs a name")

    catalogue = {i.id: i for i in db.session.query(Ingredient).all()}
    drink_id = int(data.get('id', 0) or 0)

    if drink_id > 0:
        drink = db.session.query(Drink).get(drink_id)
        if not drink:
            raise NotFound("No such recipe: %d" % drink_id)
    else:
        # Drink() builds its own DrinkName and wires the relationship.
        drink = Drink()
        drink.popular = False
        db.session.add(drink)
        db.session.flush()

    _apply_recipe(drink, data, catalogue)
    db.session.commit()

    dispensers = _dispenser_map()
    return DrinkOut(**_drink_json(drink, dispensers, _pour_counts()))


def _delete_drink(drink):
    """Tear down a recipe and everything hanging off it. Caller commits.

    The name row goes last: the drink holds the foreign key into it, so it has
    to be gone before the name can be.
    """

    name = drink.name
    for row in list(drink.ingredients):
        db.session.delete(row)
    for row in list(drink.steps):
        db.session.delete(row)
    db.session.delete(drink)
    db.session.flush()
    if name:
        db.session.delete(name)


def _invalidate_menu_cache():
    """Drop the cached menus after menu membership changes.

    app.mc is a bare dict when memcached is not running, hence the guard.
    """

    mc = getattr(app, 'mc', None)
    if not hasattr(mc, 'delete'):
        return
    for key in ("top_drinks", "other_drinks", "available_drink_list"):
        mc.delete(key)


def _requested_ids(data):
    ids = data.get('ids')
    if not isinstance(ids, list) or not ids:
        raise BadRequest("ids must be a non-empty list")
    try:
        return [int(i) for i in ids]
    except (TypeError, ValueError):
        raise BadRequest("ids must all be integers")


@app.route('/ws/recipe/<int:drink_id>', methods=["DELETE"])
@login_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_recipe_delete(drink_id):
    drink = db.session.query(Drink).get(drink_id)
    if not drink:
        raise NotFound("No such recipe: %d" % drink_id)

    _delete_drink(drink)
    db.session.commit()
    _invalidate_menu_cache()
    return Ok()


@app.route('/ws/recipes/bulk', methods=["POST"])
@login_required
@api.validate(resp=Spec(HTTP_200=BulkUpdated))
def ws_recipes_bulk_update():
    """Apply one set of changes across many recipes.

    Unknown ids are skipped rather than failing the batch: the admin list can
    race a delete from another browser, and taking the whole edit down over one
    stale row would be worse than quietly updating the rest.
    """

    data = request.json or {}
    ids = _requested_ids(data)
    changes = data.get('changes') or {}
    if not isinstance(changes, dict) or not changes:
        raise BadRequest("changes must be a non-empty object")

    unknown = set(changes) - {'style', 'style_id', 'available'}
    if unknown:
        raise BadRequest("cannot bulk-set: %s" % ", ".join(sorted(unknown)))

    drinks = db.session.query(Drink).filter(Drink.id.in_(ids)).all()
    for drink in drinks:
        if 'style' in changes or 'style_id' in changes:
            drink.style_id = _style_id(changes)
        if 'available' in changes:
            # The editorial on-menu flag, not whether the hardware can pour it.
            drink.available = bool(changes['available'])

    db.session.commit()
    if 'available' in changes:
        _invalidate_menu_cache()

    return BulkUpdated(updated=len(drinks))


@app.route('/ws/recipes/bulk/delete', methods=["POST"])
@login_required
@api.validate(resp=Spec(HTTP_200=Deleted))
def ws_recipes_bulk_delete():
    data = request.json or {}
    ids = _requested_ids(data)

    drinks = db.session.query(Drink).filter(Drink.id.in_(ids)).all()
    for drink in drinks:
        _delete_drink(drink)

    db.session.commit()
    _invalidate_menu_cache()

    return Deleted(deleted=len(drinks))


@app.route('/ws/drink/<int:drink_id>/image', methods=["POST"])
@login_required
@api.validate(resp=Spec(HTTP_200=ImageSaved))
def ws_drink_image_upload(drink_id):
    """Attach a picture to a drink for one theme."""
    drink = db.session.query(Drink).get(drink_id)
    if not drink:
        raise NotFound("No such recipe: %d" % drink_id)

    mode = request.form.get('mode', 'light')
    # Either a file, or an address to fetch it from -- saving a download and
    # re-upload just to get a picture off the web.
    source_url = request.form.get('url')
    if source_url:
        url = images.save_from_url('drinks', drink_id, mode, source_url)
    else:
        url = images.save_upload('drinks', drink_id, mode, request.files.get('file'))
    if mode == 'dark':
        drink.image_dark = url
    else:
        drink.image_light = url
    db.session.commit()

    return ImageSaved(url=url)


@app.route('/ws/drink/<int:drink_id>/image', methods=["DELETE"])
@login_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_drink_image_delete(drink_id):
    drink = db.session.query(Drink).get(drink_id)
    if not drink:
        raise NotFound("No such recipe: %d" % drink_id)

    mode = request.args.get('mode', 'light')
    if mode == 'dark':
        images.remove_upload(drink.image_dark)
        drink.image_dark = ''
    else:
        images.remove_upload(drink.image_light)
        drink.image_light = ''
    db.session.commit()
    return Ok()


# --- menu sections ---------------------------------------------------------

@app.route('/ws/styles')
@login_required
@api.validate(resp=Spec(HTTP_200=List[StyleOut]))
def ws_styles():
    """Every menu section, in the order the menu shows them."""
    styles = (db.session.query(DrinkStyle)
              .order_by(DrinkStyle.sort_order, db.func.lower(DrinkStyle.name)).all())
    counts = dict(db.session.query(Drink.style_id, db.func.count(Drink.id))
                  .group_by(Drink.style_id).all())
    return [StyleOut(**dict(s.json(), drinks=counts.get(s.id, 0))) for s in styles]


@app.route('/ws/styles/save', methods=['POST'])
@login_required
@api.validate(resp=Spec(HTTP_200=List[StyleOut]))
def ws_styles_save():
    """Create, rename and reorder sections in one write.

    Body: [{"id": 0, "name": "Tiki", "sort_order": 2}, ...] -- id 0 creates.

    The whole list travels because dragging one section past another renumbers
    both, and sending them separately walks the menu through orders nobody
    asked for.
    """
    rows = request.json
    if not isinstance(rows, list):
        raise BadRequest("Expected a list of styles")

    seen = set()
    for row in rows:
        name = (row.get('name') or '').strip()
        if not name:
            raise BadRequest("A section needs a name")
        if name.lower() in seen:
            raise BadRequest("Two sections cannot both be called %s" % name)
        seen.add(name.lower())

    out = []
    for index, row in enumerate(rows):
        style_id = int(row.get('id') or 0)
        if style_id:
            style = db.session.get(DrinkStyle, style_id)
            if style is None:
                raise BadRequest("No such style: %d" % style_id)
        else:
            style = DrinkStyle()
            db.session.add(style)
        style.name = (row['name'] or '').strip()
        style.sort_order = int(row.get('sort_order', index) or 0)
        out.append(style)

    db.session.commit()
    _invalidate_menu_cache()
    return [StyleOut(**s.json()) for s in out]


@app.route('/ws/styles/<int:style_id>', methods=['DELETE'])
@login_required
@api.validate(resp=Spec(HTTP_200=Unfiled))
def ws_style_delete(style_id):
    """Remove a section. Its drinks stay, unfiled.

    Deleting a heading is not a way to delete the drinks under it, and asking
    for confirmation about that is a worse answer than simply not doing it.
    """
    style = db.session.get(DrinkStyle, style_id)
    if style is None:
        raise NotFound("No such style: %d" % style_id)

    orphaned = (db.session.query(Drink).filter(Drink.style_id == style_id)
                .update({'style_id': None}, synchronize_session=False))
    db.session.delete(style)
    db.session.commit()
    _invalidate_menu_cache()
    return Unfiled(unfiled=orphaned)


@app.route('/ws/recipes/arrange', methods=['POST'])
@login_required
@api.validate(resp=Spec(HTTP_200=Arranged))
def ws_recipes_arrange():
    """Where drinks sit on the menu: which section, and in what order.

    Body: [{"id": 12, "style_id": 3, "sort_order": 0}, ...]

    One drag moves a drink and renumbers whichever drinks it landed among, so
    a single gesture is several rows changing at once -- the same reason the
    ingredient tree writes in bulk.
    """
    rows = request.json
    if not isinstance(rows, list):
        raise BadRequest("Expected a list of drinks")

    known = {s.id for s in db.session.query(DrinkStyle).all()}
    drinks = {d.id: d for d in db.session.query(Drink).all()}

    pending = []
    for row in rows:
        drink = drinks.get(int(row.get('id') or 0))
        if drink is None:
            raise BadRequest("Unknown drink: %s" % row.get('id'))
        style_id = int(row.get('style_id') or 0) or None
        if style_id is not None and style_id not in known:
            raise BadRequest("No such style: %d" % style_id)
        pending.append((drink, style_id, int(row.get('sort_order') or 0)))

    for drink, style_id, order in pending:
        drink.style_id = style_id
        drink.sort_order = order

    db.session.commit()
    _invalidate_menu_cache()
    return Arranged(arranged=len(pending))
