# -*- coding: utf-8 -*-
import json
import logging
from typing import List
from time import sleep
from werkzeug.exceptions import (ServiceUnavailable, InternalServerError,
                                 BadRequest, Unauthorized)
from bartendro import app, db, levels, mixer, naming
from bartendro.palette import distinct_colours
from flask import Flask, request
from flask_login import current_user
from bartendro.model.drink import Drink
from bartendro.model.ingredient import Ingredient
from bartendro.model.dispenser import Dispenser
from bartendro import fsm
from bartendro.error import BartendroBusyError, BartendroBrokenError, BartendroCantPourError, BartendroCurrentSenseError
from bartendro.router import driver
from bartendro.router.driver import MOTOR_DIRECTION_FORWARD, MOTOR_DIRECTION_BACKWARD
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.auth import admin_required, staff_required
from bartendro.schema import (Ok, Outcome, DispenserInfo, DispenserTicks,
                              LedsApplied, ColoursAssigned, DispenserSettings,
                              ColourAssignment)

log = logging.getLogger('bartendro')


def _connected(index):
    """Whether the chain answers at this position. Assumes yes if it cannot say."""
    driver = getattr(app, 'driver', None)
    if driver is None or not hasattr(driver, 'has_dispenser'):
        return True
    try:
        return bool(driver.has_dispenser(index))
    except Exception:
        return True


@app.route('/ws/dispensers')
@staff_required
@api.validate(resp=Spec(HTTP_200=List[DispenserInfo]))
def ws_dispensers_list():
    # Imported here rather than at the top: container.py reads this module for
    # the light-pushing below, and at module level that would be a cycle.
    from bartendro.view.ws.container import on_each_pump

    dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()
    vessels = on_each_pump(dispensers)
    return [
        DispenserInfo(
            id=d.id,
            ingredient_id=d.ingredient_id or 0,
            ingredient_name=naming.full(d.ingredient.name) if d.ingredient else '',
            # What is actually standing here, for a bar that tags its bottles.
            # None on every machine that does not, which is most of them.
            container=vessels.get(d.id),
            level_reading=d.level_reading or 0,
            # What the machine believes, rather than what the column last had
            # written to it. On a machine with no sensors and no tagged bottles
            # those differ: the column holds whatever the sensors left behind
            # when they were last switched on, and this reads OK.
            level_state=levels.state_of(d),
            led_color=d.led_color or '',
            # Whether a pump actually answers at this place in the chain. A
            # bottle assigned to a position with no pump behind it cannot be
            # poured, and saying so here is the difference between a machine
            # that looks fine and one that explains itself.
            connected=_connected(i),
        )
        for i, d in enumerate(dispensers)
    ]


@app.route('/ws/dispensers/save', methods=['POST'])
@admin_required
@api.validate(json=DispenserSettings, resp=Spec(HTTP_200=Ok))
def ws_dispensers_save():
    """What is in each bottle, and what colour its pump glows.

    A row carries only what it means to change -- `model_fields_set` is the
    difference between a colour that was cleared and one that was not
    mentioned, which a model full of defaults would flatten into each other.
    """
    relit = []
    for item in request.context.json.root:
        d = db.session.query(Dispenser).filter_by(id=item.id).first()
        if not d:
            continue
        sent = item.model_fields_set
        if 'ingredient_id' in sent:
            d.ingredient_id = item.ingredient_id
        if 'led_color' in sent:
            colour = item.led_color.strip()
            if colour and parse_colour(colour) is None:
                raise BadRequest("A colour looks like #rrggbb, not %r" % colour)
            d.led_color = colour
            relit.append(d)
    db.session.commit()

    # Pushed after the write, so what the pumps are showing agrees with what
    # was saved even if the hardware is unreachable and this does nothing.
    if relit:
        show_dispenser_lights()
    try:
        app.mc.delete("top_drinks")
        app.mc.delete("other_drinks")
        app.mc.delete("available_drink_list")
    except Exception:
        pass
    try:
        app.mixer.check_levels()
    except Exception:
        pass
    return Ok()


# Running a pump by hand, stopping it, reading its ticks: bar-side maintenance
# rather than serving a drink, so these want a staff login. They used to be
# governed by must_login_to_dispense -- which is about whether a *customer*
# must say who they are before being served -- and `off`, `test` and `ticks`
# were not governed by anything at all, so anyone on the machine's own wifi
# could run a bottle dry.

@app.route('/ws/dispenser/<int:disp>/on', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_dispenser_on(disp):
    return run_dispenser(disp, True)


@app.route('/ws/dispenser/<int:disp>/on/reverse', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_dispenser_reverse(disp):
    return run_dispenser(disp, False)

def run_dispenser(disp, forward):
    if forward:
        app.driver.set_motor_direction(disp - 1, MOTOR_DIRECTION_FORWARD)
    else:
        app.driver.set_motor_direction(disp - 1, MOTOR_DIRECTION_BACKWARD)

    if not app.driver.start(disp - 1):
        err = "Failed to start dispenser %d" % disp
        log.error(err)
        return Outcome(ok=False, message=err)

    return Outcome(ok=True)

@app.route('/ws/dispenser/<int:disp>/off', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_dispenser_off(disp):
    if app.options.must_login_to_dispense and not current_user.is_authenticated:
        raise Unauthorized("Log in to use the pumps")

    # Dispensers are numbered from one on the screen and from zero in the
    # driver. Stopping converted; setting the direction did not, so turning
    # off the last dispenser addressed one past the end and took the request
    # down with an IndexError.
    index = disp - 1

    err = ""
    if not app.driver.stop(index):
        err = "Failed to stop dispenser %d" % disp
        log.error(err)

    app.driver.set_motor_direction(index, MOTOR_DIRECTION_FORWARD)

    return Outcome(ok=not err, message=err)

@app.route('/ws/dispenser/<int:disp>/ticks')
@staff_required
@api.validate(resp=Spec(HTTP_200=DispenserTicks))
def ws_dispenser_ticks(disp):
    """How many turns this pump has counted. Read only; moves nothing.

    The board stops a dispense from the interrupt its hall sensor raises and
    from nowhere else, so when a pump runs and never stops, the question is
    whether that sensor is reporting at all. Reading this before and after
    running the motor answers it without anyone having to watch the pump.
    """
    index = disp - 1
    if not app.driver.has_dispenser(index):
        raise BadRequest("No pump answers at dispenser %d." % disp)

    ticks = app.driver.get_saved_tick_count(index)
    dispensing, over_current = app.driver.is_dispensing(index)
    return DispenserTicks(
        dispenser=disp,
        ticks=ticks,
        dispensing=dispensing,
        over_current=over_current,
    )


@app.route('/ws/dispenser/<int:disp>/test', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_dispenser_test(disp):
    if app.options.must_login_to_dispense and not current_user.is_authenticated:
        raise Unauthorized("Log in to use the pumps")

    if app.globals.get_state() == fsm.STATE_ERROR:
        return Outcome(ok=False, message="Bartendro needs attention before it can do that.")

    dispenser = db.session.query(Dispenser).filter_by(id=disp).first()
    if not dispenser:
        return Outcome(ok=False, message="There is no dispenser %d." % disp)

    try:
        # A test moves real liquid out of a real bottle, and unlike a pump run
        # by hand it knows exactly how much. So it counts.
        served_by = app.mixer.dispense_ml(dispenser, app.options.test_dispense_ml)
    except BartendroCantPourError as err:
        # A refusal is not a crash. This one carries the instruction that
        # gets the pump working again, so it has to reach the screen.
        log.error("Test of dispenser %d refused: %s", disp, err)
        raise BadRequest(str(err))
    except BartendroBrokenError as err:
        # Said out loud rather than collapsed into a bare 500: when a pump
        # will not stop, the reason is the entire point of the test.
        log.error("Test of dispenser %d failed: %s", disp, err)
        raise InternalServerError(str(err))

    levels.drew({pump: app.options.test_dispense_ml
                 for pump in (served_by or {}).values()})
    return Outcome(ok=True)

@app.route('/ws/clean', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_dispenser_clean():
    if app.options.must_login_to_dispense and not current_user.is_authenticated:
        raise Unauthorized("Log in to use the pumps")

    if app.globals.get_state() == fsm.STATE_ERROR:
        return Outcome(ok=False, message="Bartendro needs attention before it can do that.")

    try:
        app.mixer.clean()
    except BartendroCantPourError as err:
        raise BadRequest(err)
    except BartendroBrokenError as err:
        raise InternalServerError(err)
    except BartendroBusyError as err:
        raise ServiceUnavailable(err)

    return Outcome(ok=True)

@app.route('/ws/clean/right', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_dispenser_clean_right():
    if app.options.must_login_to_dispense and not current_user.is_authenticated:
        raise Unauthorized("Log in to use the pumps")

    if app.globals.get_state() == fsm.STATE_ERROR:
        return Outcome(ok=False, message="Bartendro needs attention before it can do that.")

    try:
        app.mixer.clean_right()
    except BartendroCantPourError as err:
        raise BadRequest(err)
    except BartendroBrokenError as err:
        raise InternalServerError(err)
    except BartendroBusyError as err:
        raise ServiceUnavailable(err)
    return Outcome(ok=True)

@app.route('/ws/clean/left', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_dispenser_clean_left():
    if app.options.must_login_to_dispense and not current_user.is_authenticated:
        raise Unauthorized("Log in to use the pumps")

    if app.globals.get_state() == fsm.STATE_ERROR:
        return Outcome(ok=False, message="Bartendro needs attention before it can do that.")

    try:
        app.mixer.clean_left()
    except BartendroCantPourError as err:
        raise BadRequest(err)
    except BartendroBrokenError as err:
        raise InternalServerError(err)
    except BartendroBusyError as err:
        raise ServiceUnavailable(err)

    return Outcome(ok=True)


def parse_colour(text):
    """"#rrggbb" as (red, green, blue), or None if it is not one."""
    text = (text or '').strip().lstrip('#')
    if len(text) != 6:
        return None
    try:
        return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def _faulted(index):
    """Whether the machine has decided this pump is not working."""
    driver = getattr(app, 'driver', None)
    if driver is None or not hasattr(driver, 'is_faulted'):
        return False
    try:
        return bool(driver.is_faulted(index))
    except Exception:  # noqa: BLE001 -- as _connected
        return False


def wanted_light(dispenser, index):
    """What this pump should be showing: a colour, the error flash, or stock.

    Stock is what a pump with no colour of its own gets, and it is a thing to
    be sent rather than a reason to send nothing: clearing a colour has to put
    the pump back, and until it is told to, it goes on showing the colour that
    was cleared.
    """
    if _faulted(index):
        return driver.ERROR
    # Only when something actually knows. level_state is whatever last wrote
    # it, and on a machine with the sensors off and no tagged bottles that is a
    # reading from whenever they were last on. `levels.state_of` is the one
    # place that tells a real answer from a leftover one.
    if levels.state_of(dispenser) == mixer.LEVEL_OUT:
        return driver.ERROR
    colour = parse_colour(dispenser.led_color)
    if colour is None:
        return driver.STOCK
    return colour


def apply_dispenser_colour(dispenser, index=None, force=False):
    """Tell one pump what to show. Quiet when it cannot be told.

    A machine with no hardware attached, or a pump that has been unplugged,
    should not turn saving a colour into an error: the colour is a preference,
    and it is pushed again whenever the lights are reapplied.

    Uploading is not showing. The board keeps its animations in a table, and
    the animation already playing holds the segments it was handed when it
    started -- so a pump sent a new colour goes on showing the old one until
    something starts it again. `show_dispenser_lights` is what does that, and
    it is why this is not called on its own.
    """
    if index is None:
        index = dispenser.id - 1
    wanted = wanted_light(dispenser, index)
    try:
        ok = bool(app.driver.show_dispenser(index, wanted, force=force))
    except Exception as err:  # noqa: BLE001 -- a dark LED is not worth a 500
        log.warning("Could not light dispenser %d: %s", dispenser.id, err)
        return False
    # Counted only when the pump ended up showing a colour of its own. Putting
    # one back to the animations it came with is work done, but it is not a
    # pump lit, and the number goes to somebody who just pressed Set lights.
    return ok and wanted != driver.STOCK


def show_dispenser_lights(show=True, force=False):
    """Put every pump right and then make them show it.

    The second half is the part that was missing for as long as the button
    existed: every colour was uploaded, every upload was acknowledged, the
    count came back as the number of pumps, and not one light changed.

    `show=False` uploads without starting anything, for callers that are about
    to start an animation of their own -- the end of a pour uploads, flashes
    the drink-done green, and lets the idle that follows it do the showing.

    `force` re-sends what a pump is believed to be showing already, for
    somebody who has just power cycled the pumps and is pressing the button
    that says so.
    """
    lit = 0
    for index, dispenser in enumerate(
            db.session.query(Dispenser).order_by(Dispenser.id).all()):
        if apply_dispenser_colour(dispenser, index, force=force):
            lit += 1
    if show:
        try:
            app.driver.show_patterns()
        except Exception as err:  # noqa: BLE001 -- as above
            log.warning("Could not start the pump animations: %s", err)
    return lit


@app.route('/ws/dispensers/leds', methods=['POST'])
@admin_required
@api.validate(resp=Spec(HTTP_200=LedsApplied))
def ws_dispensers_leds():
    """Push every stored colour to the pumps.

    Wanted after a restart, after swapping a board, or after turning the mode
    on -- the lights live in the dispensers' own memory and a power cycle
    forgets them. Which is why this one is sent whether or not the pumps are
    believed to know it already: being wrong about that is the reason to press
    it.
    """
    return LedsApplied(lit=show_dispenser_lights(force=True))


@app.route('/ws/dispensers/leds/assign', methods=['POST'])
@admin_required
@api.validate(json=ColourAssignment, resp=Spec(HTTP_200=ColoursAssigned))
def ws_dispensers_assign_colours():
    """Hand out a colour to every pump that has not been given one.

    Body: {"replace": false} -- true to redo the lot.

    Filling the gaps by default, because the usual reason to press this twice
    is that a pump was added, and the second press should not reshuffle a bar
    somebody has already learned. Anything chosen by hand is a choice, and
    choices are kept.
    """
    replace = request.context.json.replace
    dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()
    if not dispensers:
        return ColoursAssigned(assigned=0)

    palette = distinct_colours(len(dispensers))
    if replace:
        wanted = dict(zip((d.id for d in dispensers), palette))
    else:
        # Only the colours nobody is already using, so a new pump gets one
        # that is not a near-twin of a pump that was there first.
        taken = {(d.led_color or '').lower() for d in dispensers if d.led_color}
        spare = [c for c in palette if c not in taken]
        wanted = {}
        for dispenser in dispensers:
            if dispenser.led_color or not spare:
                continue
            wanted[dispenser.id] = spare.pop(0)

    for dispenser in dispensers:
        if dispenser.id in wanted:
            dispenser.led_color = wanted[dispenser.id]
    db.session.commit()

    if wanted:
        show_dispenser_lights()

    return ColoursAssigned(assigned=len(wanted))
