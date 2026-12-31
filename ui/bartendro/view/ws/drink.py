# -*- coding: utf-8 -*-
"""Drink and recipe web services, backed by the database."""

from time import time

from flask import request
from flask_login import current_user
from werkzeug.exceptions import (ServiceUnavailable, BadRequest, Forbidden,
                                 InternalServerError, NotFound, Unauthorized)

from bartendro import app, db, images, mixer, naming
from bartendro.model import units
from bartendro.options import store_options
from bartendro.model.dispenser import Dispenser
from bartendro.model.vessel import Vessel
from bartendro.model.drink import Drink
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.pour import Pour, PourIngredient
from bartendro.view.ws.vessel import held_glass, pour_ceiling
from typing import List
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.auth import admin_required, device_required, staff_required
from bartendro.schema import (Ok, Outcome, Poured, Deleted, BulkUpdated,
                              Unfiled, Arranged, ImageSaved,
                              Drink as DrinkOut, DrinkStyle as StyleOut,
                              PourRequest, RecipeDraft, RecipeBulkUpdate,
                              RecipeBulkDelete, StyleDrafts, MenuPlacements,
                              ShotList, ShotOption)
from bartendro.model.drink_name import DrinkName
from bartendro.model.drink_step import DrinkStep
from bartendro.model.drink_style import DrinkStyle
from bartendro.model.ingredient import (
    Ingredient, CHARACTER_ALCOHOL, CHARACTER_TART, CHARACTER_SWEET,
    CHARACTER_BITTER, TYPE_ALCOHOL, TYPE_BITTERS, TYPE_GARNISH, TYPE_MIXER,
    TYPE_UNKNOWN, pourable_when_cutoff)
from bartendro import levels, pantry, preferences
from bartendro.mixer import LEVEL_OUT
from bartendro import substitution

# Who delivers a given ingredient for this drink, on this machine, right now.
ROLE_MACHINE = 'machine'
ROLE_HAND = 'hand'
ROLE_MISSING = 'missing'

#: What the menu calls each flavour. `alcohol` is still spelled here, and only
#: here: it is a retired value, and a database that has not run the migration
#: which clears it should still be described accurately rather than have its
#: spirits reported as tasting of nothing. What actually carries alcohol is
#: `abv`, on every line.
CHARACTER_NAMES = {
    CHARACTER_ALCOHOL: 'alcohol',
    CHARACTER_TART: 'tart',
    CHARACTER_SWEET: 'sweet',
    CHARACTER_BITTER: 'bitter',
}

#: What the menu calls each kind of bottle. A garnish is the one the drink card
#: acts on -- it is listed apart from what the machine pours, because nothing
#: perches a lime wheel through a length of tubing.
TYPE_NAMES = {
    TYPE_ALCOHOL: 'alcohol',
    TYPE_MIXER: 'mixer',
    TYPE_BITTERS: 'bitters',
    TYPE_GARNISH: 'garnish',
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
    """Whether this dispenser has anything left to give.

    Asked of levels rather than of the sensor setting. A sensor sweep is no
    longer the only thing that can call a bottle empty -- a pump carrying a
    measured vessel counts down as it pours -- and a pump carrying neither
    still answers OK, which is what leaves an untagged machine as it was.
    """
    return levels.state_of(dispenser) != LEVEL_OUT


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
    """How many times each recipe has been made.

    Pours with no recipe -- shots, custom mixes -- group under None and are
    dropped: this counts drinks on the menu, and nothing on the menu is None.
    """
    rows = (db.session.query(Pour.drink_id, db.func.count(Pour.id))
            .filter(Pour.drink_id != None)  # noqa: E711
            .group_by(Pour.drink_id).all())
    return {drink_id: count for drink_id, count in rows}


def _price_per_ml(ingredient, dispenser_id):
    """What a millilitre of this cost, from the bottle that actually served it.

    `bottle_cost` lives on the ingredient, which means two pumps of the same
    gin share one price -- and they are two bottles, bought separately, quite
    possibly at different prices. The vessel on the pump is where a price
    belongs, and until the pour log recorded which pump served a line there was
    no way to reach it.

    The ingredient is still the fallback, and it is the everyday answer: a bar
    that has not tagged its bottles, or has not priced the one on that pump,
    gets exactly the figure it always did. A vessel is stamped with the
    catalogue's price when it is tapped onto a pump, so the two only ever
    differ where somebody has said they should.

    None from both means nobody has priced it. Not zero -- unpriced and free
    are different facts, and a total that treats the first as the second is a
    total nobody should trust.
    """
    if dispenser_id:
        dispenser = db.session.get(Dispenser, dispenser_id)
        if dispenser is not None and dispenser.vessel_id:
            vessel = db.session.get(Vessel, dispenser.vessel_id)
            if vessel is not None and vessel.cost_per_ml is not None:
                return vessel.cost_per_ml
    return ingredient.cost_per_ml if ingredient else None


def _record_pour(drink, recipe, size_ml, served_by=None, when=None):
    """Write down what just happened, ingredient by ingredient.

    `recipe` is the plan the pumps were actually given: keyed by the ingredient
    that poured, after any substitution, and after a mix has been divided
    between its parts. This is the only moment that is known. The report used
    to reconstruct it afterwards by joining the log to the recipe as it stands
    now, so editing a recipe rewrote last month's history -- and it recorded no
    volumes at all, because the old log kept only a total.

    `served_by` is what the mixer came back with: which pump each of those
    ingredients actually left. Also the only moment it is known, and for a
    sharper reason -- a bar may have two bottles of the same gin plumbed in,
    exactly one of them pours, and the choice was made inside the pour lock
    from levels read a moment earlier. An ingredient nobody pumped is simply
    not in it.

    The drink's name is copied rather than referenced, so a rename or a delete
    does not take the history with it.

    Who it was for comes from the session, which a guest gets by swiping the
    glass in their hand -- so the attribution is a side effect of the thing
    they were going to do anyway, rather than a login nobody at a party will
    sit through. Both stay null when nobody swiped, which is a normal pour and
    not a gap.
    """

    poured_for = current_user.id if current_user.is_authenticated else None
    glass = held_glass(current_user)

    pour = Pour(
        time=int(time()) if when is None else when,
        drink_id=drink.id if drink else None,
        drink_name=drink.name.name if drink else '',
        size_ml=int(round(size_ml)),
        vessel_id=glass.id if glass else None,
        user_id=poured_for,
    )
    db.session.add(pour)
    # The lines need the pour's id, and nothing is committed until they are all
    # written: half a pour in the log is worse than none of it.
    db.session.flush()

    # Strength and price are copied out of the catalogue here rather than
    # joined to it later, for the same reason the drink's name is copied: the
    # catalogue describes the bottle on the machine now, and neither "what did
    # Saturday cost" nor "how strong was Saturday" is a question about now.
    # Re-branding a pump or buying the next bottle cheaper would otherwise
    # silently rewrite the history of both.
    served_by = served_by or {}
    for ingredient_id, ml in recipe.items():
        ingredient = db.session.get(Ingredient, ingredient_id)
        dispenser_id = served_by.get(ingredient_id)
        # Priced from the vessel that served it where there is one, and from
        # the catalogue otherwise. The strength beside it stays the
        # ingredient's: what a thing costs is a fact about the bottle it came
        # out of, and how strong it is is a fact about the liquid.
        per_ml = _price_per_ml(ingredient, dispenser_id)
        db.session.add(PourIngredient(
            pour_id=pour.id,
            ingredient_id=ingredient_id,
            ml=ml,
            abv=float(ingredient.abv or 0) if ingredient else None,
            # None, not 0: an unpriced bottle and a free one are different
            # facts, and a total that treats the first as the second is a
            # total nobody should trust.
            cost=(per_ml * ml) if per_ml is not None else None,
            dispenser_id=dispenser_id,
        ))
    db.session.commit()

    # And take it off what the vessels on those pumps are believed to hold.
    # After the commit rather than inside it: the log is the record and has to
    # be durable on its own, where the count is a running estimate that a
    # refill resets. If the process died between the two, a bottle would read
    # very slightly full -- which is the same thing that happens every time
    # somebody purges a line, and is what a refill on the dispensers page is
    # for.
    levels.drew({served_by[i]: ml for i, ml in recipe.items() if i in served_by})
    return pour


def _line_json(line, total_ml, total_parts, dispensers):
    """One recipe line, with who delivers it resolved for this machine.

    Three roles, because the UI has to tell them apart: the pump delivers it,
    a person delivers it as the recipe always intended, or nobody can deliver
    it and the drink cannot be made. Collapsing the last two -- as reporting
    only "not dispensed" does -- makes a missing bottle look like a garnish.
    """
    ml = line.volume_ml(total_ml=total_ml, total_parts=total_parts)
    # On the bar rather than plumbed in. It says what happens when nothing is
    # loaded -- a person pours it and the drink is still makeable -- and
    # nothing about what happens when something is. A bottle of it standing on
    # a pump is a bottle on a pump.
    external = bool(line.ingredient.external)
    # A plan rather than a single answer, because an ingredient can be made
    # from others: one recipe line becomes several pours in proportion.
    rule = preferences.get(line.drink_id, line.ingredient_id)
    first = preferences.preferred(line.ingredient, rule)
    plan = preferences.plan(line.ingredient, dispensers, ml or 0, rule) \
        if line.is_dispensable else None
    dispensed = plan is not None
    made = dispensed and len(plan) > 1
    poured = plan[0][0] if dispensed else None
    substituted = dispensed and not made and poured.id != line.ingredient_id

    if not line.is_dispensable:
        # A garnish or a dash: below what a pump can meter, so always a
        # person's job and never a shortfall.
        role = ROLE_HAND
    elif dispensed:
        role = ROLE_MACHINE
    elif external:
        # Nothing loaded can pour it, and nothing was ever meant to. That is
        # the whole of what the flag says, and the only place it is asked.
        role = ROLE_HAND
    elif ml is not None and ml < units.MIN_BLOCKING_ML:
        # Too little to be worth blocking a drink over; ask for it by hand.
        role = ROLE_HAND
    else:
        role = ROLE_MISSING

    return {
        'ingredient_id': line.ingredient_id,
        'choice': rule or None,
        'preferred_name': naming.full(first.name) if first else '',
        'expected_abv': (first or line.ingredient).abv,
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
                        'short_name': naming.short(i.name), 'ml': round(v, 2)}
                       for i, v in plan] if made else None),
        'abv': _plan_abv(plan, ml) if dispensed else (line.ingredient.abv or 0),
        # What it tastes of, and whether anyone pumps it: two questions, and
        # an egg white that is also a spirit has to be able to answer both.
        'character': CHARACTER_NAMES.get(line.ingredient.character, 'none'),
        'type': TYPE_NAMES.get(line.ingredient.type or TYPE_UNKNOWN, 'unknown'),
        'external': external,
        'value': line.value,
        'unit': units.UNIT_NAMES.get(line.unit, 'parts'),
        'amount': units.format_amount(line.value, line.unit),
        'ml': round(ml, 2) if ml is not None else None,
        'role': role,
        'dispensed': role == ROLE_MACHINE,
        'manual': role != ROLE_MACHINE,
        # The stored flag, which none of the three above can be read back as:
        # `manual` here means "nobody is pumping this", which is equally true
        # of a bottle that is simply not loaded, and `role` collapses a
        # deliberate by-hand line together with an external one and with an
        # amount too small to pump. The editor needs the recipe as written.
        'by_hand': bool(line.manual),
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
    #
    # A garnish takes no share of either: it contributes nothing to the drink
    # but the look and smell of it, so a part spent on one is a part the pumps
    # do not pour. A cherry written as one part of a thirty-part whiskey sour
    # held four of its hundred and twenty millilitres, and the card offered
    # them to the guest as millilitres of cherry.
    #
    # Everything else takes its share whoever ends up pouring it. "30 ml cream"
    # is a real volume, and one part of four is a quarter of the drink, whether
    # that is a pump's job tonight or a person's.
    absolute_ml = 0.0
    total_parts = 0.0
    for line in drink.ingredients:
        if line.is_garnish:
            continue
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

    stock = pantry.stock()
    missing = [n for n in pantry.manual_items(drink, lines) if stock.get(n) is False] if stock else []
    blockers.extend(missing)
    return {
        'pantry_missing': missing,
        'id': drink.id,
        'name': drink.name.name,
        'desc': drink.desc or '',
        # The name is what a menu prints; the id and rank are what an editor
        # drags around. Sending all three keeps the customer screen from
        # needing to know styles are rows now.
        'style': drink.style.name if drink.style else '',
        'style_id': drink.style_id or 0,
        'style_rank': (drink.style.sort_order or 0) if drink.style else 0,
        # True for an unfiled drink, whose heading is the Other one and whose
        # switch is a setting. A drink cannot be in a section that is not
        # there, so the only False here is a section somebody hid.
        'style_shown': bool(drink.style.shown) if drink.style else True,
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
        # How far down that list the machine's own turn comes. Sent rather than
        # worked out from the steps, because it is a fact about the recipe and
        # nothing in a step says it.
        'steps_before_pour': drink.steps_before_pour or 0,
    }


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


def _refuse_if_cut_off(recipe=None):
    """Stop serving somebody the bar's own limit says has had enough.

    Asked about the drink as well as the person. A cutoff is about alcohol, so
    a pour with none in it was never what anybody was cut off from: a glass of
    water, a soda, a virgin drink built entirely out of things that carry no
    alcohol all go through. Somebody who has had enough can still order for
    themselves, which is a better thing than a machine that answers every
    press with a refusal until they walk away.

    `recipe` is what the pumps are about to be given, after substitutions and
    after a mix is broken into its parts, so the strengths read here are the
    strengths of what will actually be in the glass. Called without one -- by
    anything that does not yet know -- it falls back to refusing, which is
    what it always did.

    Imported here rather than at the top: the blood-alcohol views import this
    module's neighbours, and the two would otherwise have to be ordered by
    hand in bartendro/__init__.

    A guess is doing the refusing, so the message says what the guess was.
    Being turned down by a machine that will not say why is worse than being
    turned down.
    """
    from bartendro.view.ws.bac import cut_off

    over = cut_off(current_user)
    if over is None:
        return

    if recipe:
        pouring = [db.session.get(Ingredient, i) for i in recipe]
        if all(pourable_when_cutoff(i) for i in pouring):
            return

    raise Forbidden(
        "The bar has stopped serving you for now -- you are estimated at "
        "%.3f. Have some water; it comes down on its own." % over['bac'])


def _refuse_if_it_will_not_fit(total_ml, batch):
    """Stop a drink that is bigger than the glass it is going into.

    A glass with a tag in its base can say how big it is, and a machine that
    knows both numbers has no business putting 340 ml into a 250 ml tumbler:
    the difference ends up on the bar, and what did make it into the glass is
    not the drink anybody chose.

    The browser has the same figure and says so before it gets here, which is
    the version a guest should ever see -- offered the size that does fit,
    mixed in the proportions they asked for. This is the backstop, because the
    browser's copy of a rule is a courtesy and the pumps are not.

    Silent on a glass nobody has measured, and on nobody holding a glass at
    all: capacity is optional, and a bar that has not filled it in gets the
    ceiling it has always had, which is none.

    A batch is exempt, like the per-ingredient ceiling above it. Somebody
    filling a jug has deliberately asked for more than a drink, and the glass
    in their hand is not where it is going.
    """
    if batch or total_ml <= 0:
        return

    glass = held_glass(current_user)
    # What the glass will take, which is a little under what it holds unless
    # the bar has said its shapes are exact. See pour_ceiling.
    capacity = pour_ceiling(glass.capacity_ml if glass else 0)
    if capacity <= 0 or total_ml <= capacity:
        return

    raise BadRequest(
        "That is %d ml and the glass you are holding takes %d ml. Pour a "
        "smaller one, or put it in something bigger." % (total_ml, capacity))


@app.route('/ws/drink/<int:drink_id>/pour', methods=["POST"])
@device_required(control=True)
@api.validate(json=PourRequest, resp=Spec(HTTP_200=Poured))
def ws_drink_pour(drink_id):
    """Pour a drink.

    Ingredient names are still accepted as keys of `volumes` so older clients
    keep working, but ids are preferred -- a name stops matching the moment
    someone renames an ingredient.
    """
    if app.options.must_login_to_dispense and not current_user.is_authenticated:
        raise Unauthorized("Log in to pour")

    order = request.context.json

    by_id = {i.id: i for i in db.session.query(Ingredient).all()}
    # Matched on the readable form as well as the stored one, so a client
    # sending "Lemon Juice" finds an ingredient stored as "Lemon {Juice}".
    by_name = {}
    for i in by_id.values():
        for spelling in (i.name, naming.full(i.name), naming.short(i.name)):
            by_name.setdefault((spelling or '').lower().strip(), i)
    dispensers = _dispenser_map()

    if drink_id and pantry.stock():
        selected = db.session.get(Drink, drink_id)
        if selected and _drink_json(selected, dispensers, {})['pantry_missing']:
            raise BadRequest("Restock missing pantry supplies before pouring")
    # Bind acceptance to this recipe, requested ingredient and current bottle.
    # Check the stored recipe too, so submitting the replacement ID directly
    # cannot bypass the question. A stale answer must never authorize a swap.
    required = {}
    rules = preferences.policies().get(preferences.PREFIX + str(drink_id), {})
    if any(rule.get('guest_alternatives') for rule in rules.values()):
        selected = db.session.get(Drink, drink_id)
        for line in selected.ingredients if selected else ():
            rule = rules.get(str(line.ingredient_id), {})
            if not line.is_dispensable or not rule.get('guest_alternatives'):
                continue
            proposed = preferences.plan(line.ingredient, dispensers, 1, rule)
            if not proposed:
                raise BadRequest('The requested bottle is no longer available')
            if len(proposed) == 1 and proposed[0][0].id in rule['guest_alternatives']:
                required[str(line.ingredient_id)] = proposed[0][0].id
    if required != order.accepted_substitutions:
        raise BadRequest('Review the current substitution before pouring')
    recipe = {}
    total_ml = 0
    for key, ml in order.volumes.items():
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
        plan = preferences.plan(ingredient, dispensers, ml, preferences.get(drink_id, ingredient.id))
        if str(ingredient.id) in required:
            required.pop(str(ingredient.id))
        if plan is None:
            # Empty and absent are different problems with different fixes --
            # one wants a new bottle, the other wants the plumbing changed.
            raise BadRequest("%s: %s" % (
                "every bottle of it is empty" if _is_loaded_but_empty(ingredient)
                else "not loaded", naming.full(ingredient.name)))

        for part, amount in _shared_ml(plan, ml):
            recipe[part.id] = recipe.get(part.id, 0) + amount
        total_ml += ml

    if required:
        raise BadRequest('Submit the original recipe ingredient for each accepted replacement')
    if not recipe:
        raise BadRequest("Nothing to pour")

    # Here rather than at the top of the handler, because the cutoff asks what
    # is about to be poured and this is the first moment that is known: keyed
    # by the ingredient that will actually pour, after substitutions, with a
    # mix already broken into its parts.
    _refuse_if_cut_off(recipe)

    # A batch is a deliberate request for a lot of liquid, so it is exempt from
    # the everyday ceiling. It is still bounded by mixer.MAX_DISPENSE, which is
    # there to stop a corrupt recipe emptying a bottle.
    if not order.batch:
        limit = int(getattr(app.options, 'max_ingredient_ml', 0) or 0)
        if limit > 0:
            for ingredient_id, ml in recipe.items():
                if ml > limit:
                    raise BadRequest(
                        "That is %d ml of one ingredient; a single drink is "
                        "limited to %d ml. Use a batch pour for more."
                        % (ml, limit))

    _refuse_if_it_will_not_fit(total_ml, order.batch)

    # Handed over so the machine's own log names what it poured. The record
    # is written here, once, and only after the pour actually happened.
    poured = db.session.get(Drink, drink_id) if drink_id > 0 else None

    try:
        # What comes back is which pump served each ingredient, which only the
        # mixer knows -- see _record_pour.
        served_by = app.mixer.make_drink(poured, recipe, fast=order.fast)
    except mixer.BartendroCantPourError as err:
        raise BadRequest(err)
    except mixer.BartendroBrokenError as err:
        raise InternalServerError(err)
    except mixer.BartendroBusyError as err:
        raise ServiceUnavailable(err)

    # Recorded whether or not there was a recipe behind it. A custom pour used
    # to be dispensed and then not written down at all, because the log had
    # nowhere to put a drink with no id.
    #
    # `total_ml` is what was asked for, which is not the sum of the lines: a
    # mix is split between its parts, and the drink is still one drink of that
    # size. Both numbers are kept, because they answer different questions.
    _record_pour(poured, recipe, total_ml, served_by)

    return Poured(ml=total_ml)


def _is_seasoning(ingredient):
    """Whether this is a bottle nobody would drink a measure of on its own.

    Bitters are a kind of bottle, not a flavour. Campari tastes bitter and is a
    perfectly good shot; two dashes of Angostura is a seasoning. `character`
    cannot tell them apart, because it records what a thing tastes of -- so
    `type` does, and this asks the shelf rather than the palate.

    It used to ask the *name*, matching the word "bitters" and walking up the
    tree, which worked until somebody typed something else. The tree walk
    survives that change and is the reason it does: a bar that files its
    bitters under a Bitters category marks the category and is done, rather
    than labelling forty bottles by hand.
    """
    seen = set()
    node = ingredient
    while node is not None and node.id not in seen:
        seen.add(node.id)
        if (node.type or TYPE_UNKNOWN) == TYPE_BITTERS:
            return True
        node = getattr(node, 'parent', None)
    return False


@app.route('/ws/shots')
@api.validate(resp=Spec(HTTP_200=ShotList))
def ws_shots_list():
    """What a guest could have a shot of.

    Public, like the menu and for the same reason: the screen somebody walks
    up to is not logged into anything, and the staff-only dispenser list is
    why there was no way to offer this at all. Nothing here says what is in
    the machine that the drinks menu does not already say.

    Whether they may then pour one is the pour's business, not this list's --
    a bar that requires a login still requires it.
    """
    # Keyed by ingredient, not by dispenser: a bar with two bottles of gin on
    # the machine has two pumps and one gin, and offering it twice is two
    # identical buttons that do the same thing. Pourable if any of them is,
    # since the mixer picks the pump.
    rows = []
    seen = {}
    # `position` and not `dispenser.id`: `has_dispenser` is asked about a place
    # in the chain, counted from zero, and every other caller converts before
    # asking -- the mixer enumerates, the ticks endpoint subtracts one. Passing
    # the primary key asked about the pump one along, so every bottle reported
    # its neighbour's presence and the last one asked about a position that
    # does not exist and came back unavailable. Counted over the whole ordered
    # list, before any of the filtering below, because the position is where a
    # pump sits and not where it sits among the ones this list happens to show.
    rows_by_id = db.session.query(Dispenser).order_by(Dispenser.id).all()
    for position, dispenser in enumerate(rows_by_id):
        if not dispenser.ingredient_id:
            continue
        ingredient = db.session.get(Ingredient, dispenser.ingredient_id)
        if ingredient is None:
            continue
        # Spirits only. A shot of cranberry juice is not a thing anybody walks
        # up to a machine for, and a list with the mixers in it buries the six
        # bottles somebody might actually want among fifteen. By abv rather
        # than by character, because abv is the fact -- it is what the machine
        # already uses to work out how drunk somebody is.
        if int(ingredient.abv or 0) <= 0:
            continue
        if _is_seasoning(ingredient):
            continue
        # The escape hatch, for what no rule catches. Last, so that reading
        # this reads in the order somebody would explain it: no alcohol, not
        # bitters, and then whatever the bar has said about the rest.
        if ingredient.exclude_from_shots:
            continue
        ready = _pourable(dispenser) and _has_pump(position)
        already = seen.get(ingredient.id)
        if already is not None:
            already.available = already.available or ready
            continue

        option = ShotOption(ingredient_id=ingredient.id,
                            name=naming.full(ingredient.name),
                            available=ready,
                            image_light=ingredient.image_light or '',
                            image_dark=ingredient.image_dark or '')
        seen[ingredient.id] = option
        rows.append(option)

    size = int(getattr(app.options, 'shot_size', 0) or 0)
    return ShotList(shots=rows, shot_size_ml=size)


@app.route('/ws/shots/<int:ingredient_id>', methods=['POST'])
@device_required(control=True)
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_shots(ingredient_id):
    if app.options.must_login_to_dispense and not current_user.is_authenticated:
        raise Unauthorized("Log in to pour")

    # `ingredient_id` is filtered before it is looked up, because 0 is the
    # sentinel an empty pump carries: asking for a shot of ingredient 0 found
    # the first pump with nothing on it and read it as a bottle of something.
    dispenser = (db.session.query(Dispenser)
                 .filter(Dispenser.ingredient_id == ingredient_id).first()
                 if ingredient_id else None)
    if not dispenser:
        return Outcome(ok=False, message="Nothing on the machine holds that.")

    # A shot of something with no alcohol in it is not what anybody was cut
    # off from. The shots list is spirits, so this is nearly always a refusal
    # -- but the rule belongs to the pour and not to the list that led to it.
    _refuse_if_cut_off({ingredient_id: app.options.shot_size})

    ml = app.options.shot_size
    # A shot goes in the same glass a drink would. Rarely a problem -- a shot
    # is small -- but a thimble is a glass too, and the rule should not depend
    # on which endpoint somebody reached for.
    _refuse_if_it_will_not_fit(ml, batch=False)

    try:
        served_by = app.mixer.dispense_shot(dispenser, ml)
    except mixer.BartendroCantPourError as err:
        raise BadRequest(err)
    except mixer.BartendroBrokenError as err:
        raise InternalServerError(err)
    except mixer.BartendroBusyError as err:
        raise ServiceUnavailable(err)

    # A shot is a pour of one ingredient and no recipe. It used to have a table
    # of its own, which existed only because changing the schema was avoided.
    # Written here rather than in the mixer for the same reason a drink is:
    # the record is the caller's business, and there was once more than one
    # place writing it.
    _record_pour(None, {ingredient_id: ml}, ml, served_by)

    return Outcome(ok=True)


def _serving_size(draft):
    """How much one serving of this recipe makes.

    A recipe written in real amounts already says how big it is: two ounces of
    gin and one of vermouth is a three ounce drink, and asking for a serving
    size on top of that invites the two to disagree. So when every line is an
    absolute amount, the size is their sum.

    Parts are a ratio and mean nothing on their own -- 5:3:3:2 is the same
    recipe at any volume -- so those recipes do need a size, and use whatever
    the editor sent, falling back to the house default.
    """

    absolute_ml = 0.0
    has_parts = False

    for item in draft.ingredients:
        unit = units.by_name(item.unit)
        if unit == units.UNIT_PARTS:
            has_parts = True
            continue
        ml = units.to_ml(item.value, unit)
        if ml:
            absolute_ml += ml

    if not has_parts and absolute_ml > 0:
        return int(round(absolute_ml))

    return (draft.sugg_size
            or int(getattr(app.options, 'drink_size', 0) or 0)
            or 120)


def _style_id(payload):
    """The style a payload names, by id or by name, creating it if need be.

    Takes anything carrying `style_id` and `style` -- a whole recipe, or the
    changes of a bulk edit. An id that was sent wins, and 0 sent deliberately
    is how a drink is unfiled; naming a style is the fallback, so a recipe can
    be imported, or typed, without anyone looking an id up first. Matched
    case-insensitively, because "Classic" and "classic" being two sections of
    the same menu is what this replaced.
    """
    if 'style_id' in payload.model_fields_set:
        if not payload.style_id:
            return None
        if db.session.get(DrinkStyle, payload.style_id) is None:
            raise BadRequest("No such style: %d" % payload.style_id)
        return payload.style_id

    name = payload.style.strip()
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


def _apply_recipe(drink, draft, catalogue):
    """Write a recipe draft onto a Drink, replacing its lines and steps."""
    drink.name.name = draft.name
    drink.name.sortname = draft.name.lower()
    drink.desc = draft.desc
    drink.style_id = _style_id(draft)
    drink.sugg_size = _serving_size(draft)
    drink.available = draft.available
    drink.image_light = draft.image_light
    drink.image_dark = draft.image_dark

    for old in list(drink.steps):
        db.session.delete(old)
    for old in list(drink.ingredients):
        db.session.delete(old)
    db.session.flush()

    # Blank lines are dropped, which puts the list the browser sent and the
    # list actually stored on different numbering -- and two things point at a
    # step by its place in the sent one. So the map is kept as they are
    # written, and both of them go through it.
    #
    # `seq` is dense for the same reason. It used to be the draft index, so a
    # blank line left a gap; ordering survived that, but it meant no two of the
    # three numberings here agreed.
    steps = []
    kept = {}
    for i, step in enumerate(draft.steps):
        if not step.text.strip():
            continue
        kept[i] = len(steps)
        row = DrinkStep(drink=drink, seq=len(steps) + 1, text=step.text)
        db.session.add(row)
        steps.append(row)
    db.session.flush()

    # Where the machine pours, counted past the blanks that went. A marker
    # sitting after the first three lines of a draft whose second line was
    # empty belongs after two stored steps, and storing the three would put a
    # step somebody wrote as preparation after the drink was made -- silently,
    # and for as long as the recipe lasts.
    #
    # Also the clamp: counting what survived cannot exceed what was stored, so
    # a payload naming a marker past the end lands at the end.
    drink.steps_before_pour = sum(1 for i in kept if i < draft.steps_before_pour)

    for item in draft.ingredients:
        ingredient = catalogue.get(item.ingredient_id)
        if ingredient is None:
            raise BadRequest("Unknown ingredient: %s" % item.ingredient_id)

        # Through the same map, because this index is into the list the browser
        # sent. Indexing the stored list with it attached the line to whatever
        # happened to be in that slot after the blanks went, or to nothing at
        # all once enough of them had.
        #
        # A line can outlive the step it was attached to, so a step that is not
        # there falls back to the implicit dispensing step rather than refusing
        # the save.
        step = steps[kept[item.step]] if item.step in kept else None

        db.session.add(DrinkIngredient(
            drink=drink, ingredient=ingredient, value=item.value,
            unit=units.by_name(item.unit), step=step, manual=item.manual))


@app.route('/ws/recipe/save', methods=["POST"])
@admin_required
@api.validate(json=RecipeDraft, resp=Spec(HTTP_200=DrinkOut))
def ws_recipe_save():
    draft = request.context.json
    # The model requires a name; this is the one that is all spaces.
    if not draft.name.strip():
        raise BadRequest("A recipe needs a name")

    catalogue = {i.id: i for i in db.session.query(Ingredient).all()}

    if draft.id > 0:
        drink = db.session.query(Drink).get(draft.id)
        if not drink:
            raise NotFound("No such recipe: %d" % draft.id)
    else:
        # Drink() builds its own DrinkName and wires the relationship.
        drink = Drink()
        drink.popular = False
        db.session.add(drink)
        db.session.flush()

    _apply_recipe(drink, draft, catalogue)
    preferences.save(drink.id, draft.ingredients, catalogue)
    _invalidate_menu_cache()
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

    # The history stays; it just stops pointing at a recipe. `pour.drink_id`
    # is declared ON DELETE SET NULL, but SQLite only honours that with
    # PRAGMA foreign_keys ON, which this database does not set -- so left to
    # the engine the rows would keep an id that resolves to nothing. Each pour
    # carries the name it was poured under, so the report reads the same
    # either way; what this prevents is the menu linking to a drink that is
    # not there.
    (db.session.query(Pour).filter(Pour.drink_id == drink.id)
     .update({'drink_id': None}, synchronize_session=False))

    preferences.save(drink.id, [], {})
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


@app.route('/ws/recipe/<int:drink_id>', methods=["DELETE"])
@admin_required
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
@admin_required
@api.validate(json=RecipeBulkUpdate, resp=Spec(HTTP_200=BulkUpdated))
def ws_recipes_bulk_update():
    """Apply one set of changes across many recipes.

    Unknown ids are skipped rather than failing the batch: the admin list can
    race a delete from another browser, and taking the whole edit down over one
    stale row would be worse than quietly updating the rest.
    """

    body = request.context.json
    changes = body.changes
    # An empty object parses, so the model cannot refuse it: a bulk edit that
    # sets nothing is a mistake worth naming rather than a silent no-op.
    sent = changes.model_fields_set
    if not sent:
        raise BadRequest("changes must set at least one of: style, style_id, available")

    drinks = db.session.query(Drink).filter(Drink.id.in_(body.ids)).all()
    for drink in drinks:
        if 'style' in sent or 'style_id' in sent:
            drink.style_id = _style_id(changes)
        if 'available' in sent:
            # The editorial on-menu flag, not whether the hardware can pour it.
            drink.available = changes.available

    db.session.commit()
    if 'available' in sent:
        _invalidate_menu_cache()

    return BulkUpdated(updated=len(drinks))


@app.route('/ws/recipes/bulk/delete', methods=["POST"])
@admin_required
@api.validate(json=RecipeBulkDelete, resp=Spec(HTTP_200=Deleted))
def ws_recipes_bulk_delete():
    drinks = (db.session.query(Drink)
              .filter(Drink.id.in_(request.context.json.ids)).all())
    for drink in drinks:
        _delete_drink(drink)

    db.session.commit()
    _invalidate_menu_cache()

    return Deleted(deleted=len(drinks))


@app.route('/ws/drink/<int:drink_id>/image', methods=["POST"])
@admin_required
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
        url = images.save_upload('drinks', drink_id, mode, request.files.get('file'),
                                 original=request.files.get('original'))
    if mode == 'dark':
        drink.image_dark = url
    else:
        drink.image_light = url
    db.session.commit()

    return ImageSaved(url=url)


@app.route('/ws/drink/<int:drink_id>/image', methods=["DELETE"])
@admin_required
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

#: The headings the menu works out for itself, and the settings that stand in
#: for the row they do not have: what each is called, where it sits among the
#: sections, and whether the menu draws it. Three settings where an ordinary
#: section has three columns, which is what lets one list carry both kinds.
DYNAMIC_SECTIONS = {
    'popular': ('popular_label', 'popular_rank', 'show_popular'),
    'unfiled': ('unfiled_label', 'unfiled_rank', 'show_unfiled'),
    'virgin': ('virgin_label', 'virgin_rank', 'show_virgin'),
    'handcrafted': ('handcrafted_label', 'handcrafted_rank', 'show_handcrafted'),
}


@app.route('/ws/styles')
@staff_required
@api.validate(resp=Spec(HTTP_200=List[StyleOut]))
def ws_styles():
    """Every menu section, in the order the menu shows them."""
    styles = (db.session.query(DrinkStyle)
              .order_by(DrinkStyle.sort_order, db.func.lower(DrinkStyle.name)).all())
    counts = dict(db.session.query(Drink.style_id, db.func.count(Drink.id))
                  .group_by(Drink.style_id).all())
    return [StyleOut(**dict(s.json(), drinks=counts.get(s.id, 0))) for s in styles]


@app.route('/ws/styles/save', methods=['POST'])
@admin_required
@api.validate(json=StyleDrafts, resp=Spec(HTTP_200=List[StyleOut]))
def ws_styles_save():
    """Create, rename and reorder sections in one write. id 0 creates.

    The whole list travels because dragging one section past another renumbers
    both, and sending them separately walks the menu through orders nobody
    asked for.

    Which is why the two sections the menu works out for itself travel in it
    too. They have no row -- Popular has no members to store and Other's
    members are the drinks pointing nowhere -- so their name and position are
    settings, and a row carrying `dynamic` names which pair. One list, one
    transaction, one running order: the alternative was the sections
    renumbering themselves densely from the list while two standalone settings
    kept whatever they had, which collides on the next drag.

    A list with no dynamic rows in it leaves those settings alone, so every
    caller that knew nothing about them still behaves exactly as it did.
    """
    rows = request.context.json.root

    seen = set()
    kinds = set()
    for row in rows:
        name = row.name.strip()
        if not name:
            raise BadRequest("A section needs a name")
        # Across the whole list, dynamic headings included. Two headings with
        # one name on one menu is the muddle this replaced, and a bar that
        # wants a curated section called Other renames the automatic one.
        if name.lower() in seen:
            raise BadRequest("Two sections cannot both be called %s" % name)
        seen.add(name.lower())

        if not row.dynamic:
            continue
        if row.id:
            raise BadRequest("%s is worked out, not a section with an id"
                             % name)
        if row.dynamic in kinds:
            raise BadRequest("The menu has one %s section, not two"
                             % row.dynamic)
        kinds.add(row.dynamic)

    out = []
    settings = {}
    for index, row in enumerate(rows):
        # Unstated order is the order they arrived in, which is what the list
        # on the screen already shows.
        position = (row.sort_order if 'sort_order' in row.model_fields_set
                    else index)

        if row.dynamic:
            label, rank, shown = DYNAMIC_SECTIONS[row.dynamic]
            settings[label] = row.name.strip()
            settings[rank] = position
            # The same field an ordinary section writes to a column. Left out
            # of the body it defaults to True, which is what every caller that
            # predates the eye sends -- and those callers are arranging, not
            # hiding, so they would have been turning Popular back on.
            if 'shown' in row.model_fields_set:
                settings[shown] = row.shown
            continue

        if row.id:
            style = db.session.get(DrinkStyle, row.id)
            if style is None:
                raise BadRequest("No such style: %d" % row.id)
        else:
            style = DrinkStyle()
            db.session.add(style)
        style.name = row.name.strip()
        style.sort_order = position
        # Only when it was said, for the reason the dynamic branch gives: a
        # body that never mentions it is arranging, and arranging must not
        # quietly put a hidden section back on the menu. A new section with no
        # opinion is shown, which is the column's own default.
        if 'shown' in row.model_fields_set:
            style.shown = row.shown
        out.append(style)

    # Both halves of one arrangement, so a failure cannot leave the rows
    # renumbered around headings that stayed where they were.
    if settings:
        store_options(settings)
    db.session.commit()
    _invalidate_menu_cache()
    return [StyleOut(**s.json()) for s in out]


@app.route('/ws/styles/<int:style_id>', methods=['DELETE'])
@admin_required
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
@admin_required
@api.validate(json=MenuPlacements, resp=Spec(HTTP_200=Arranged))
def ws_recipes_arrange():
    """Where drinks sit on the menu: which section, and in what order.

    One drag moves a drink and renumbers whichever drinks it landed among, so
    a single gesture is several rows changing at once -- the same reason the
    ingredient tree writes in bulk.
    """
    known = {s.id for s in db.session.query(DrinkStyle).all()}
    drinks = {d.id: d for d in db.session.query(Drink).all()}

    pending = []
    for row in request.context.json.root:
        drink = drinks.get(row.id)
        if drink is None:
            raise BadRequest("Unknown drink: %s" % row.id)
        style_id = row.style_id or None
        if style_id is not None and style_id not in known:
            raise BadRequest("No such style: %d" % style_id)
        pending.append((drink, style_id, row.sort_order))

    for drink, style_id, order in pending:
        drink.style_id = style_id
        drink.sort_order = order

    db.session.commit()
    _invalidate_menu_cache()
    return Arranged(arranged=len(pending))
