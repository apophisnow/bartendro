# -*- coding: utf-8 -*-
"""The vessels that stand on the pumps, and what is left in each.

A refill has always been invisible to this machine. `level_state` is the only
notion it has of whether there is liquid in a bottle, it is written by a sensor
sweep and by nothing else, and the sensors are off by default -- so on a stock
machine nothing ever tells it a bottle came back.

A container is how somebody tells it. The tag is on the vessel rather than on
the pump, because the vessel is what a person picks up: they plug a fresh jug
in and hold it against the reader, and the machine learns what is on that pump
and that it is full. One act, done with one hand, by somebody whose other hand
is holding a bottle.

Nothing here is on the pour path. `Dispenser.ingredient_id` is still what
pours; scanning a vessel writes it along with everything else, so the mixer,
availability and composition are untouched by any of this.
"""

from time import time

from flask import request
from flask_login import current_user
from spectree import Response as Spec
from werkzeug.exceptions import BadRequest, Conflict, Forbidden, NotFound

from bartendro import app, db, levels, mixer
from bartendro import naming
from bartendro.auth import staff_required
from bartendro.model.glass import Glass, GONE, IN_SERVICE
from bartendro.model.glass_type import GlassType
from bartendro.model.refill import Refill
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient
from bartendro.schema import (Container as ContainerOut, ContainerDraft,
                              ContainerFill, ContainerList, ContainerScan, Ok,
                              ScanResult)
from bartendro.spec import api
from bartendro.view.ws.dispenser import show_dispenser_lights
from bartendro.view.ws.glass import (normalise, standing_on_a_pump,
                                     _refuse_a_taken_tag,
                                     _refuse_if_tags_are_off)
from bartendro.view.ws.misc import session_for


def containers_enabled():
    """Whether this bar tags the vessels on its pumps.

    The same switch as glasses, because they are the same thing: a vessel on a
    pump is a `glass` row with a dispenser pointing at it -- see model/glass.py
    -- and it is entered, tagged, shaped and retired through the machinery the
    glassware page already uses. There was a third switch for bottles, from
    when they were a table of their own with their own tags, their own shapes
    and their own tab. Asking a bar to turn on two things to get one is asking
    it to understand an implementation detail it should never see.

    Tolerating options not being loaded, as the pour path does: a startup
    failure should show as the startup error it is, rather than as a reader
    that has quietly stopped recognising bottles.
    """
    return bool(getattr(getattr(app, 'options', None), 'nfc_glasses', False))


def _refuse_if_containers_are_off():
    _refuse_if_tags_are_off()
    if not containers_enabled():
        raise Forbidden("This bar does not tag its glassware")


def _on_which_pump(vessel_ids):
    """Which pump each of those vessels is standing on, in one query."""
    if not vessel_ids:
        return {}
    rows = (db.session.query(Dispenser.glass_id, Dispenser.id)
            .filter(Dispenser.glass_id.in_(vessel_ids)).all())
    return {vessel_id: pump for vessel_id, pump in rows}


def _last_filled(vessel_ids):
    """When each of those was last filled up, by container id.

    One query for the whole list rather than one per row, the way the glasses
    page reads its last drinks: a bar with thirty vessels would otherwise be a
    query a line.
    """
    if not vessel_ids:
        return {}
    rows = (db.session.query(Refill.glass_id,
                             db.func.max(Refill.at).label('at'))
            .filter(Refill.glass_id.in_(vessel_ids),
                    # When something went in, which is not the same as when
                    # somebody pressed the button. Nothing writes a fill of
                    # nothing any more -- see `_fill_up` -- but the rows one
                    # used to write are still there, and a vessel that reads
                    # "filled just now" with nothing in it is the sentence
                    # this was all about.
                    Refill.volume_ml > 0)
            .group_by(Refill.glass_id).all())
    return {vessel_id: at or 0 for vessel_id, at in rows}


def _out(container, pumps=None, filled=None):
    if pumps is None:
        pumps = _on_which_pump([container.id]) if container.id else {}
    if filled is None:
        filled = _last_filled([container.id]) if container.id else {}
    ingredient = (db.session.get(Ingredient, container.ingredient_id)
                  if container.ingredient_id else None)
    low_at, out_at = levels.thresholds(container)
    return ContainerOut(
        id=container.id,
        nfc_uid=container.nfc_uid or '',
        label=container.label or '',
        type_id=container.type_id or 0,
        type_name=(container.type.name if container.type else ''),
        ingredient_id=container.ingredient_id or 0,
        ingredient_name=naming.full(ingredient.name) if ingredient else '',
        capacity_ml=container.capacity_ml or 0,
        remaining_ml=container.remaining_ml or 0,
        filled_ml=container.filled_ml or 0,
        low_ml=container.low_ml or 0,
        out_ml=container.out_ml or 0,
        # What the machine will actually do with this vessel, worked out in the
        # one place that knows the house rules.
        low_at_ml=low_at,
        out_at_ml=out_at,
        cost=container.cost or 0,
        dispenser_id=pumps.get(container.id, 0),
        filled_at=filled.get(container.id, 0),
        retired=container.service == GONE,
        created_at=container.created_at or 0,
    )


def container_out(container):
    """The public shape of one vessel, for the screens outside this file."""
    return _out(container)


def on_each_pump(dispensers):
    """The vessel standing on each of those pumps, by dispenser id.

    For the dispensers listing, which draws every pump the machine has: a
    lookup per row would be fifteen queries to answer one question, and the
    usual answer is that there are no vessels at all.
    """
    wanted = {d.glass_id: d.id for d in dispensers if d.glass_id}
    if not wanted:
        return {}
    rows = (db.session.query(Glass)
            .filter(Glass.id.in_(wanted)).all())
    pumps = {container.id: wanted[container.id] for container in rows}
    filled = _last_filled(list(pumps))
    return {wanted[row.id]: _out(row, pumps, filled) for row in rows}


def container_with_tag(uid):
    """The vessel that tag is on, or None. A glass is not a bottle."""
    # Imported through glass.py's lookup so retired tags are refused in one
    # place: a sticker peeled off a bottle is not a bottle.
    from bartendro.view.ws.glass import tag_for

    tag = tag_for(uid)
    if tag is None or tag.glass_id is None:
        return None
    return db.session.get(Glass, tag.glass_id)


# --- the act ------------------------------------------------------------------

def _what_that_much_costs(container, volume_ml):
    """What that much of what this vessel holds is worth, or None.

    Per millilitre, times what went in. A vessel is not a bottle: half a litre
    out of a 750 ml bottle is two thirds of that bottle's price, and a jar that
    holds more than the bottle does costs more than one. The old answer was the
    bottle's price whatever went in, which was right only when the two happened
    to be the same size -- and that case still gets the same number, since a
    full bottle's worth at the per-millilitre price is the bottle price.

    The rate is the catalogue's and nothing else's. There is no way to type a
    price onto a vessel any more: one was there, and it was how a whole
    bottle's price got attached to half a bottle's worth. Re-pricing an
    ingredient is the one place a price is ever said.

    What keeps an old fill from moving when that price changes is that this is
    worked out once, at the moment of filling, and the answer is stamped onto
    the vessel -- `cost` against `filled_ml`, which is the rate. A catalogue
    re-price reaches the next fill and nothing already standing on a pump.

    None rather than 0 where the catalogue has no price, for the reason
    `Ingredient.cost_per_ml` gives: unpriced and free are different answers.
    """
    if not volume_ml:
        return None
    ingredient = (db.session.get(Ingredient, container.ingredient_id)
                  if container.ingredient_id else None)
    per_ml = ingredient.cost_per_ml if ingredient is not None else None
    if per_ml is None:
        return None
    return float(volume_ml) * per_ml


def holds_now(container, ingredient_id):
    """Say what this vessel holds, and re-price it for the new liquid.

    The price on a vessel is a stamp taken at the moment it was filled, and a
    repurposed jug that keeps it is not merely carrying a stale figure: it is
    carrying the price of somebody else's drink. A jug of vodka turned over to
    tap water went on charging what the vodka cost -- eight pence a millilitre
    -- and the orders page added a glass of water into the evening's takings
    without a murmur.

    Nothing else moves the stamp, and nothing else should: a catalogue
    re-price reaches the next fill and never what is already standing on a
    pump, which is what keeps last month's history still costing what last
    month cost. That is exactly why the liquid changing has to be handled
    here. It is the one event that makes the old stamp describe the wrong
    thing rather than an out-of-date version of the right one.

    Hence the guard. Re-stamping on every save would quietly hand the vessel
    the catalogue's current rate, which is the rule above undone by accident.

    0 where the new ingredient has no price, which `cost_per_ml` reads back as
    "nobody has said" rather than "free" -- the true answer for tap water, and
    the one that keeps it off a total instead of in it at zero.
    """
    was = container.ingredient_id or None
    container.ingredient_id = ingredient_id or None
    if container.ingredient_id == was:
        return
    container.cost = _what_that_much_costs(container, container.filled_ml) or 0


def _fill_up(container, dispenser, now, volume_ml=None, cost=None):
    """Say this vessel has been filled, and write down that somebody said so.

    `volume_ml` is what actually went in, and defaults to the capacity: a
    bottle put on a pump is a full bottle, which is the everyday act. A jug
    somebody decanted three cartons into says so instead, and the price is
    divided by that rather than by what the jug would hold.

    The snapshot is the point of the row. Juice re-priced next month must not
    rewrite what tonight cost, which is the rule `PourIngredient` already
    follows for a pour.
    """
    went_in = container.capacity_ml or 0 if volume_ml is None else volume_ml

    if cost is not None:
        # Only ever a blend the caller has already worked out -- a top-up,
        # where what is already in there keeps the rate it was stamped with.
        paid = cost
    else:
        paid = _what_that_much_costs(container, went_in) or 0

    container.remaining_ml = went_in
    container.filled_ml = went_in
    container.cost = paid

    if not went_in:
        # Nothing measurable went in, so there is nothing to write down. This
        # is a vessel nobody has measured and whose ingredient has no catalogue
        # bottle either -- the machine knows neither how big it is nor how much
        # of it there is, and a refill row claiming otherwise is what makes the
        # screen say "filled just now" over a jug it cannot measure. The pump
        # still goes back into service; that is the caller's business and does
        # not depend on any of this.
        return

    db.session.add(Refill(
        glass_id=container.id,
        dispenser_id=dispenser.id if dispenser is not None else None,
        ingredient_id=container.ingredient_id,
        volume_ml=went_in,
        capacity_ml=container.capacity_ml or 0,
        cost=paid,
        at=now,
        # Null for a refill by a browser nobody is logged into, which is the
        # ordinary state of the bar tablet. Worth recording when it is there
        # and not worth refusing when it is not.
        by_user_id=current_user.id if current_user.is_authenticated else None,
    ))


def _stand_on(container, dispenser):
    """Put a vessel on a pump, taking whatever was there off it.

    Both directions of the ingredient, because either half can be the one that
    knows. A vessel entered by tapping it onto a stocked pump takes what that
    pump holds; a vessel that already knows what it holds tells the pump. The
    first is how a bar starts tagging bottles without retyping its shelf.
    """
    if container.ingredient_id:
        dispenser.ingredient_id = container.ingredient_id
    elif dispenser.ingredient_id:
        container.ingredient_id = dispenser.ingredient_id

    # A vessel nobody has measured takes the catalogue bottle's size as it
    # arrives, exactly as one entered by tapping it onto a pump does. One rule
    # for how big the thing is, wherever it came from: without it a jar entered
    # on the glassware page with no size stands on a pump holding nothing
    # measurable, the fill below puts nothing in it, and the screen reads
    # "0 of 828 ml, filled just now" over a jug somebody has just filled.
    #
    # A starting point rather than an answer, like every other use of these two
    # -- the jug on the machine may be nothing like the bottle in the
    # catalogue, and the dispensers page is where that gets corrected.
    if not container.capacity_ml and container.ingredient_id:
        catalogue = db.session.get(Ingredient, container.ingredient_id)
        if catalogue is not None:
            container.capacity_ml = catalogue.bottle_ml or 0

    # Nobody is drinking out of a vessel with a tube in it. On a pump, in a
    # hand, or on the shelf -- never two of those, which is the invariant the
    # one vessel table rests on. Standing a glass on a pump is a perfectly
    # ordinary thing to do with a mason jar, so the claim gives way rather than
    # the act being refused.
    container.user_id = None
    container.claimed_at = 0

    # A vessel stands on one pump. Clearing it off any other is what makes
    # moving a bottle a single act rather than two.
    (db.session.query(Dispenser)
     .filter(Dispenser.glass_id == container.id,
             Dispenser.id != dispenser.id)
     .update({'glass_id': None}, synchronize_session=False))
    dispenser.glass_id = container.id


def _after_stocking():
    """The follow-through a dispenser change already has.

    Lifted from `ws_dispensers_save`, which does exactly this for the same
    reason: what is loaded decides what is on the menu, and the menu is cached.
    """
    try:
        app.mc.delete("top_drinks")
        app.mc.delete("other_drinks")
        app.mc.delete("available_drink_list")
    except Exception:  # noqa: BLE001 -- a cold cache is not worth a 500
        pass
    try:
        show_dispenser_lights()
    except Exception:  # noqa: BLE001 -- nor is a dark LED
        pass
    try:
        app.mixer.check_levels()
    except Exception:  # noqa: BLE001 -- nor is a missing sensor
        pass


@app.route('/ws/containers/scan', methods=['POST'])
@staff_required
@api.validate(json=ContainerScan, resp=Spec(HTTP_200=ScanResult))
def ws_container_scan():
    """Tap a bottle in. Either onto a pump, or to say it is full again.

    The whole point of doing it by tag: stocking the machine is a physical act
    with both hands full, and the alternative is finding a pump in a list while
    holding a two-litre jug.

    With a pump given, the vessel goes on it. Without one, it is filled up
    wherever it already stands -- the everyday case, since the same jug comes
    back to the same pump all night.

    A tag the machine has never seen is entered as it goes, the way the
    glassware page enters a crate of tumblers: what it holds comes from the
    pump it is being put on, and what it holds a full measure of comes from
    what that ingredient's bottle is recorded as holding. Stopping to ask would
    make this slower than the list it replaces, and every number is correctable
    on the containers page afterwards.

    The one thing it will stop to ask is what is going on a pump nobody has
    stocked yet, because then neither half knows: a pump set to nothing pours
    nothing, and a vessel entered against it records nothing about what it
    holds either. `ingredient_id` is the screen answering that, and being told
    outright beats either inference, so it wins over both.

    Assigning fills up as well, because putting a bottle on a pump is what
    somebody does with a full one. A part-full vessel being moved is the
    exception, and the containers page is where its count gets corrected.
    """
    _refuse_if_containers_are_off()

    body = request.context.json
    uid = normalise(body.nfc_uid)
    if not uid:
        raise BadRequest("That scan carried no tag")

    dispenser = None
    if body.dispenser_id:
        dispenser = db.session.get(Dispenser, body.dispenser_id)
        if dispenser is None:
            raise NotFound("There is no dispenser %d" % body.dispenser_id)

    going_on = None
    if body.ingredient_id:
        going_on = db.session.get(Ingredient, body.ingredient_id)
        if going_on is None:
            raise BadRequest("No such ingredient")

    now = int(time())
    container = container_with_tag(uid)

    # Refused before anything is written rather than after: a vessel entered
    # and then rejected would be a row somebody has to go and find.
    if (dispenser is not None and going_on is None
            and not dispenser.ingredient_id
            and not (container is not None and container.ingredient_id)):
        raise BadRequest("Say what is going on pump %d" % dispenser.id)

    if container is None:
        if dispenser is None:
            raise BadRequest("That bottle is new. Say which pump it goes on.")
        # A tag already meaning something else says so plainly rather than
        # failing on the uniqueness rule underneath.
        _refuse_a_taken_tag(uid)
        ingredient = going_on or (db.session.get(Ingredient,
                                                 dispenser.ingredient_id)
                                  if dispenser.ingredient_id else None)
        container = Glass(
            uid, '',
            ingredient_id=ingredient.id if ingredient else None,
            # What a full one holds, and what one costs, as the catalogue
            # records them. A starting point rather than an answer: the vessel
            # on the machine may be a decanted half of that bottle.
            capacity_ml=(ingredient.bottle_ml or 0) if ingredient else 0,
            cost=(ingredient.bottle_cost or 0) if ingredient else 0,
            created_at=now)
        db.session.add(container)
        db.session.flush()
    elif container.service == GONE:
        raise Conflict("That bottle was retired")

    if dispenser is None:
        dispenser = (db.session.query(Dispenser)
                     .filter(Dispenser.glass_id == container.id).first())
        if dispenser is None:
            raise BadRequest("That bottle is on no pump. Say which one.")
    else:
        # Before standing it on, so the pump takes it from the vessel by the
        # one route rather than by a second one written here.
        if going_on is not None:
            container.ingredient_id = going_on.id
        _stand_on(container, dispenser)

    _fill_up(container, dispenser, now)
    # A full bottle is not an empty one, whatever the last sensor sweep said.
    # With the sensors on, the next sweep is ground truth and overwrites this;
    # with them off -- which is the default -- this is the only thing that ever
    # puts a pump back into service.
    dispenser.level_state = mixer.LEVEL_OK
    db.session.commit()

    _after_stocking()
    return ScanResult(status='container', nfc_uid=uid,
                      container=_out(container), session=session_for())


# --- the vessels themselves ---------------------------------------------------

@app.route('/ws/containers')
@staff_required
@api.validate(resp=Spec(HTTP_200=ContainerList))
def ws_containers_list():
    """Every vessel standing on a pump.

    The pumps' half of the vessel table and not the whole of it -- see
    `standing_on_a_pump` in glass.py. A bar with forty tagged tumblers keeps
    them on the glassware page, where there is something to be done with them.
    """
    rows = (db.session.query(Glass)
            .filter(Glass.service != GONE, standing_on_a_pump())
            .order_by(Glass.label, Glass.id).all())
    ids = [row.id for row in rows]
    pumps = _on_which_pump(ids)
    filled = _last_filled(ids)
    return ContainerList(containers=[_out(row, pumps, filled) for row in rows])


@app.route('/ws/containers/<int:vessel_id>', methods=['POST'])
@staff_required
@api.validate(json=ContainerDraft, resp=Spec(HTTP_200=ContainerOut))
def ws_container_save(vessel_id):
    """Correct a vessel: its label, its size, what it holds.

    Changing the size does not change what is believed to be left. The two are
    different facts -- how big the jug is, and how much is in it -- and
    somebody correcting a capacity typo is not telling the machine a refill
    happened. Tapping it in is how that gets said.
    """
    container = db.session.get(Glass, vessel_id)
    if container is None:
        raise NotFound("No such bottle: %d" % vessel_id)

    draft = request.context.json
    sent = draft.model_fields_set

    if 'nfc_uid' in sent:
        uid = normalise(draft.nfc_uid)
        if not uid:
            raise BadRequest("A bottle needs the tag that is on it")
        if uid != container.nfc_uid:
            _refuse_a_taken_tag(uid)
            container.tag.uid = uid
    if 'label' in sent:
        container.label = draft.label.strip()
    if 'ingredient_id' in sent:
        if draft.ingredient_id and db.session.get(
                Ingredient, draft.ingredient_id) is None:
            raise BadRequest("No such ingredient")
        holds_now(container, draft.ingredient_id)
        # The pump follows the bottle. Somebody who has just said this jug
        # holds cranberry has said what pump 4 pours, and leaving those
        # disagreeing is how a machine starts serving the wrong thing.
        pump = (db.session.query(Dispenser)
                .filter(Dispenser.glass_id == container.id).first())
        if pump is not None and container.ingredient_id:
            pump.ingredient_id = container.ingredient_id
    if 'type_id' in sent:
        kind = (db.session.get(GlassType, draft.type_id)
                if draft.type_id else None)
        if draft.type_id and kind is None:
            raise BadRequest("No such glass type")
        container.type_id = draft.type_id or None
        # Only the blanks. A shape says how big one of these usually is, and
        # `ws_glass_create` stamps that on as a vessel is entered -- but a jug
        # already carrying figures has been measured or corrected by somebody,
        # and saying what shape it is must not quietly undo that. Filling in
        # what was never answered is the whole use of naming a shape after the
        # fact.
        if kind is not None:
            if not container.capacity_ml:
                container.capacity_ml = kind.capacity_ml or 0
            if not container.low_ml:
                container.low_ml = kind.low_ml or 0
            if not container.out_ml:
                container.out_ml = kind.out_ml or 0
    if 'capacity_ml' in sent:
        container.capacity_ml = draft.capacity_ml or 0
    # 0 puts either back to the house rule, which is the only way to say "no
    # opinion" once one has been given.
    if 'low_ml' in sent:
        container.low_ml = max(0, draft.low_ml or 0)
    if 'out_ml' in sent:
        container.out_ml = max(0, draft.out_ml or 0)

    db.session.commit()
    return _out(container)


@app.route('/ws/containers/<int:vessel_id>/refill', methods=['POST'])
@staff_required
@api.validate(json=ContainerFill, resp=Spec(HTTP_200=ContainerOut))
def ws_container_refill(vessel_id):
    """Say what has gone into a vessel.

    An empty body is the everyday act and the one the whole flow is built
    around: a vessel is scanned because somebody has just filled it, so it is
    full, at the catalogue's rate. The same act as tapping it, for a bar whose
    reader is across the room or whose sticker has stopped reading.

    `volume_ml` is the exception -- two cartons of juice into a four-litre jug,
    which ends up part full. It is the one thing the machine cannot work out
    for itself; what that much cost it works out itself, per millilitre, and
    stamps on.

    Nothing may go in past the brim. A jug recorded as holding more than it
    holds makes every figure drawn from it wrong -- what is left, how full it
    reads, what a pour out of it costs -- and none of them say why.
    """
    body = request.context.json
    container = db.session.get(Glass, vessel_id)
    if container is None:
        raise NotFound("No such bottle: %d" % vessel_id)
    if container.service == GONE:
        raise Conflict("That bottle was retired")

    if body.volume_ml < 0:
        raise BadRequest("A fill is not a negative amount")
    if body.ingredient_id:
        if db.session.get(Ingredient, body.ingredient_id) is None:
            raise BadRequest("No such ingredient")
        container.ingredient_id = body.ingredient_id

    capacity = float(container.capacity_ml or 0)
    asked = body.volume_ml or None

    # What stays, and what it is worth. Only a top-up keeps anything; a plain
    # fill replaces. The rate is the one stamped on when that liquid went in,
    # so a catalogue re-price since does not rewrite it.
    left = float(container.remaining_ml or 0) if body.top_up else 0.0
    kept_worth = left * (container.cost_per_ml or 0)

    # Absent means to the top, which is the capacity less whatever is staying
    # in it -- not a capacity poured on top of it.
    went_in = asked if asked is not None else max(0.0, capacity - left)

    if capacity and went_in + left > capacity:
        # The two numbers somebody can check against the thing in their hands,
        # and what is already in it when that is what makes the difference.
        raise BadRequest(
            "That is %d ml into something that holds %d ml%s. Pour less, or "
            "correct its size." % (
                went_in, int(capacity),
                " with %d ml already in it" % left if left else ""))

    fresh_worth = _what_that_much_costs(container, went_in)
    paid = (fresh_worth or 0) + kept_worth

    dispenser = (db.session.query(Dispenser)
                 .filter(Dispenser.glass_id == container.id).first())
    _fill_up(container, dispenser, int(time()),
             volume_ml=went_in + left, cost=paid)
    if dispenser is not None:
        dispenser.level_state = mixer.LEVEL_OK
    db.session.commit()

    if dispenser is not None:
        _after_stocking()
    return _out(container)


@app.route('/ws/containers/<int:vessel_id>', methods=['DELETE'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_container_retire(vessel_id):
    """Take a vessel out of use, keeping what it poured.

    Retired rather than deleted, like everything a refill points at. It comes
    off whatever pump it was on, because a bottle that has been thrown away is
    not standing on anything -- and its tag goes with it, so the sticker can be
    put on something else.
    """
    container = db.session.get(Glass, vessel_id)
    if container is None:
        raise NotFound("No such bottle: %d" % vessel_id)

    container.service = GONE
    container.remaining_ml = 0
    if container.tag is not None:
        container.tag.retired = True
    (db.session.query(Dispenser)
     .filter(Dispenser.glass_id == container.id)
     .update({'glass_id': None}, synchronize_session=False))
    db.session.commit()
    return Ok()
