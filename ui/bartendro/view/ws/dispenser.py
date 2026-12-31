# -*- coding: utf-8 -*-
import logging
import threading
from typing import List
from werkzeug.exceptions import (ServiceUnavailable, InternalServerError,
                                 BadRequest, Forbidden, Unauthorized)
from bartendro import app, db, levels, mixer, naming
from flask_login import current_user
from bartendro.model.dispenser import Dispenser
from bartendro import fsm
from bartendro.error import BartendroBusyError, BartendroBrokenError, BartendroCantPourError
from bartendro.router import driver
from bartendro.router.driver import MOTOR_DIRECTION_FORWARD, MOTOR_DIRECTION_BACKWARD
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.auth import admin_required, staff_required
from bartendro.schema import (Outcome, DispenserInfo, DispenserPointedAt,
                              DispenserTicks, LedsApplied)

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


def _pump_id(index):
    """The id the pump at this position reported, or None if none did."""
    driver = getattr(app, 'driver', None)
    ids = getattr(driver, 'dispenser_ids', None) or []
    if getattr(driver, 'software_only', False) or not 0 <= index < len(ids):
        return None
    return ids[index] if ids[index] >= 0 else None


@app.route('/ws/dispensers')
@staff_required
@api.validate(resp=Spec(HTTP_200=List[DispenserInfo]))
def ws_dispensers_list():
    # Imported here rather than at the top: container.py reads this module for
    # the light-pushing below, and at module level that would be a cycle.
    from bartendro.view.ws.vessel import on_each_pump

    dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()
    vessels = on_each_pump(dispensers)
    return [
        DispenserInfo(
            id=d.id,
            ingredient_id=d.ingredient_id or 0,
            ingredient_name=naming.full(d.ingredient.name) if d.ingredient else '',
            # What is actually standing here, for a bar that tags its bottles.
            # None on every machine that does not, which is most of them.
            vessel=vessels.get(d.id),
            level_reading=d.level_reading or 0,
            # What the machine believes, rather than what the column last had
            # written to it. On a machine with no sensors and no tagged bottles
            # those differ: the column holds whatever the sensors left behind
            # when they were last switched on, and this reads OK.
            level_state=levels.state_of(d),
            # Whether a pump actually answers at this place in the chain. A
            # bottle assigned to a position with no pump behind it cannot be
            # poured, and saying so here is the difference between a machine
            # that looks fine and one that explains itself.
            connected=_connected(i),
            pump_id=_pump_id(i),
        )
        for i, d in enumerate(dispensers)
    ]


# What is in each bottle used to be written here, straight onto the dispenser
# row, and that was the bug: a pump could be told it held water while a jug of
# vodka stood on it, and the jug went on charging vodka prices. What a pump
# holds is now a copy of what is standing on it and is written in exactly one
# place -- `loaded_with` in container.py. Loading and unloading a pump live
# beside it, with the vessel they are really about.


# Running a pump by hand, stopping it, reading its ticks: bar-side maintenance
# rather than serving a drink, so none of these is governed by
# must_login_to_dispense, which is about whether a *customer* must say who they
# are before being served. `off`, `test` and `ticks` were governed by nothing at
# all, so anyone on the machine's own wifi could run a bottle dry.
#
# Running one by hand is behind a switch, off by default. It is the only thing
# here that pours an amount nobody asked for and nobody counts: `drew`
# deliberately ignores a hand-run pump, because the machine cannot know how long
# somebody held the button -- so a bottle emptied this way leaves a count saying
# it is full and a bar that finds out mid-drink. Everything needed during
# service is measured instead: a shot, a test dispense, a fill.
#
# A switch rather than an admin-only rule, because which it is depends on the
# bar. Somewhere with one person who built the machine wants the buttons; a
# busy bar with six bartenders does not want a row of them beside the stocking
# controls. Enforced here and not only hidden on the screen: a button nobody
# can see is not a permission.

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

def _refuse_if_hand_running_is_off():
    """The switch, tolerating options not being loaded as the pour path does."""
    if not bool(getattr(getattr(app, 'options', None),
                        'manual_pump_control', False)):
        raise Forbidden("This bar does not run its pumps by hand")


def run_dispenser(disp, forward):
    _refuse_if_hand_running_is_off()
    direction = MOTOR_DIRECTION_FORWARD if forward else MOTOR_DIRECTION_BACKWARD

    # Nothing is started unless the pump said which way it is about to turn.
    # A board keeps the last direction it was given and `off` below leaves that
    # forwards, so a dropped packet is not a pump that fails to start -- it is
    # a pump that runs forwards while somebody holds the Reverse button, empties
    # the line back into the bottle and reads as the machine ignoring them.
    if not app.driver.set_motor_direction(disp - 1, direction):
        err = ("Dispenser %d did not say which way it would turn, so it was "
               "not started." % disp)
        log.error(err)
        return Outcome(ok=False, message=err)

    if not app.driver.start(disp - 1):
        err = "Failed to start dispenser %d" % disp
        log.error(err)
        return Outcome(ok=False, message=err)

    return Outcome(ok=True)

@app.route('/ws/dispenser/<int:disp>/off', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_dispenser_off(disp):
    """Stop a pump.

    Deliberately not behind `manual_pump_control`, unlike starting one. Turning
    the switch off while a pump is running would otherwise leave a pump running
    and no way to stop it, and there is no reading of that setting under which
    "you may not stop it" is what somebody meant.
    """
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

    # Left pointing forwards, which is what everything else assumes it will
    # find. Said out loud when it does not take rather than passed over: the
    # board keeps whatever it last heard, so a pump this failed on is sitting
    # in reverse, and the only sign of it otherwise is the next thing to run
    # going the wrong way. Not folded into `err`, because the pump did stop
    # and that is what was asked for.
    if not app.driver.set_motor_direction(index, MOTOR_DIRECTION_FORWARD):
        log.warning("Dispenser %d did not take the direction reset; it is "
                    "still set to run backwards.", disp)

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
    """What this pump should be showing: the error flash, or stock.

    Stock is a thing to be sent rather than a reason to send nothing. A pump
    goes on showing whatever it was last given until something tells it
    otherwise, so putting one back is an instruction of its own -- which is
    what takes an emptied pump off the alarm flash when a bottle is refilled.

    A pump could once be given a colour of its own here, chosen on the
    dispensers page. It went: fifteen pumps meant fifteen colours to remember,
    which is not a thing anybody remembers, and the question it was there to
    answer -- which of these is pump 5 -- is answered better by pointing at
    one. See `point_at_dispenser`.
    """
    if _faulted(index):
        return driver.ERROR
    # Only when something actually knows. level_state is whatever last wrote
    # it, and on a machine with the sensors off and no tagged bottles that is a
    # reading from whenever they were last on. `levels.state_of` is the one
    # place that tells a real answer from a leftover one.
    if levels.state_of(dispenser) == mixer.LEVEL_OUT:
        return driver.ERROR
    return driver.STOCK


def apply_dispenser_light(dispenser, index=None, force=False):
    """Tell one pump what to show. Quiet when it cannot be told.

    A machine with no hardware attached, or a pump that has been unplugged,
    should not turn a level change into an error: the lights are decoration
    over the top of a machine that pours either way, and they are pushed again
    whenever anything reapplies them.

    Uploading is not showing. The board keeps its animations in a table, and
    the animation already playing holds the segments it was handed when it
    started -- so a pump sent a new pattern goes on showing the old one until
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
    # Counted only when the pump ended up saying something. Putting one back to
    # the animations it came with is work done, and it is not a pump lit.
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
        if apply_dispenser_light(dispenser, index, force=force):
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
    """Put every pump's light back to what it should be showing.

    Wanted after a restart, after swapping a board, or after power cycling the
    pumps -- the patterns live in the dispensers' own memory and are forgotten
    with the power. Which is why this is sent whether or not the pumps are
    believed to know it already: being wrong about that is the reason to press
    it.

    Also the way out of `point_at_dispenser` below, which is what its timer
    calls.
    """
    return LedsApplied(lit=show_dispenser_lights(force=True))


# --- which one of these is pump 5? -------------------------------------------
#
# The question this answers used to be answered by giving each pump a colour on
# the settings page. That did not work: fifteen colours is fifteen things to
# remember, a bar swaps bottles between pumps all evening, and the colours live
# in the boards' own memory so a power cycle lost the lot.
#
# Pointing at one works because it is asked and answered in the same moment.
# Somebody is standing at the machine with a bottle wondering which of fifteen
# identical pumps is the one on screen; everything else goes dark and the
# answer is the only thing still lit.

#: How long the rest of the bar stays dark.
#:
#: Long enough to look behind the machine, short enough that somebody who
#: wandered off mid-hunt has not left the bar dark. It comes back on its own
#: whatever happens to the browser that asked -- a screen locked, a tab closed,
#: a phone out of range -- because the one thing this must not do is leave a
#: working machine looking broken.
POINT_SECONDS = 20

#: The pump being pointed at, lit white: the brightest a three-colour LED does,
#: and the one colour that cannot be mistaken for the stock animation.
POINT_COLOUR = (255, 255, 255)
#: Everything else, off. Darkness is what makes the other one obvious; dimming
#: the rest would leave fifteen lit pumps and one lit slightly more.
POINT_DARK = (0, 0, 0)

#: Cancels the pending restore when a second pump is pointed at before the
#: first has finished. One machine, one set of lights, one timer.
_pointing = {'timer': None}


def _stop_pointing():
    timer = _pointing.pop('timer', None)
    _pointing['timer'] = None
    if timer is not None:
        timer.cancel()


def point_at_dispenser(dispenser_id, seconds=POINT_SECONDS):
    """Light one pump and darken the rest, then put them all back.

    Returns the number of pumps that were spoken to. The restore runs on a
    daemon timer with an application context of its own: it reads the
    dispensers to work out what each should go back to, and the thread it runs
    on has neither by default.
    """
    dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()
    if not dispensers:
        return 0

    _stop_pointing()

    spoken = 0
    for index, dispenser in enumerate(dispensers):
        want = POINT_COLOUR if dispenser.id == dispenser_id else POINT_DARK
        try:
            # `force`, because a pump already dark from the last time somebody
            # pressed this is a pump the driver believes needs no telling --
            # and the whole point is that it is dark right now.
            if app.driver.show_dispenser(index, want, force=True):
                spoken += 1
        except Exception as err:  # noqa: BLE001 -- as everywhere else here
            log.warning("Could not point at dispenser %d: %s",
                        dispenser.id, err)
    try:
        app.driver.show_patterns()
    except Exception as err:  # noqa: BLE001
        log.warning("Could not start the pump animations: %s", err)

    def restore():
        _pointing['timer'] = None
        try:
            with app.app_context():
                show_dispenser_lights(force=True)
        except Exception as err:  # noqa: BLE001 -- nobody is listening
            log.warning("Could not put the lights back: %s", err)

    timer = threading.Timer(max(1, seconds), restore)
    timer.daemon = True
    _pointing['timer'] = timer
    timer.start()
    return spoken


@app.route('/ws/dispensers/<int:dispenser_id>/point', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=DispenserPointedAt))
def ws_dispenser_point(dispenser_id):
    """Show me this one.

    Staff rather than admin: whoever is behind the machine with a bottle in
    their hand is the person who needs to know which pump this is, and that is
    the same login that may run a pump by hand or test one.
    """
    dispenser = db.session.query(Dispenser).filter_by(id=dispenser_id).first()
    if dispenser is None:
        raise BadRequest("There is no dispenser %d" % dispenser_id)

    point_at_dispenser(dispenser.id)
    return DispenserPointedAt(dispenser_id=dispenser.id,
                              seconds=POINT_SECONDS)


@app.route('/ws/dispenser/<int:disp>/recover', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_dispenser_recover(disp):
    """Check one pump, leaving all other ports and assignments intact."""
    from bartendro.global_lock import BartendroLock
    from bartendro.view.ws.drink import _invalidate_menu_cache
    if not 1 <= disp <= driver.MAX_DISPENSERS:
        raise BadRequest('Invalid pump number')
    try:
        with BartendroLock(app.globals):
            if app.globals.get_state() not in fsm.end_states:
                raise ServiceUnavailable('Wait for the current operation to finish')
            was_faulted = app.driver.is_faulted(disp - 1)
            ok, message = app.driver.recover_port(disp - 1)
            if ok:
                app.mixer.disp_count = app.driver.count()
                _invalidate_menu_cache()
                if was_faulted and app.globals.get_state() in (fsm.STATE_ERROR, fsm.STATE_HARD_OUT):
                    if app.driver.faulted:
                        message += ' Check the other faulted pumps before resuming service.'
                    else:
                        app.mixer.reset()
            return Outcome(ok=ok, message='Pump %d · %s' % (disp, message))
    except (BartendroBusyError, BartendroBrokenError, OSError) as err:
        raise ServiceUnavailable(str(err)) from err
