# -*- coding: utf-8 -*-
"""Whether there is anything left in a bottle, and how the machine knows.

There are two ways to know, and until now only one of them existed. A liquid
level sensor reads the bottle and says; `use_liquid_level_sensors` is off by
default, so on a stock machine nothing ever said, and `level_state` held
whatever the last sweep left behind whenever the sensors were last switched on.

The second way is arithmetic. A vessel knows how much it holds, a fill
says it is full, and every pour now records which pump served it -- so what is
left is what went in minus what has come out. No hardware, no calibration, and
it works on the configuration almost every machine is actually in.

Which gives `level_state` three writers, so the precedence is settled here, in
one place, rather than discovered at each reader:

  - a **sensor sweep** wins wherever the sensors are on. It is ground truth:
    it reads the bottle rather than reasoning about it.
  - the **count** drives it where they are off and the pump carries a vessel
    whose size somebody has said. That is the whole of what this module adds.
  - a **refill** resets the count either way, because somebody has just looked
    at the bottle and put a full one on.

A pump carrying no vessel, or one nobody has measured, is exactly as it was:
nothing claims to know, and `state_of` answers OK so that every reader goes on
pouring from it. That is the fallback the entire feature rests on -- a bar that
never tags a bottle must not notice any of this.
"""

from bartendro import app, db
from bartendro.model.vessel import Vessel
from bartendro.model.dispenser import Dispenser

#: The tri-state `dispenser.level_state` holds. Defined here rather than in the
#: mixer, which imports them from this module: the mixer asks this file what a
#: level means, and a constant cannot live on both sides of that.
LEVEL_OUT = 0
LEVEL_OK = 1
LEVEL_LOW = 2

# The house rules, for a vessel nobody has had an opinion about. Both are
# overridden per vessel -- `low_ml` and `out_ml` there -- because both are
# facts about a physical object rather than about millilitres in general. See
# model/vessel.py.

#: Under this much of what it holds, a vessel reads as low.
#:
#: A fraction, because "low" means "fetch a replacement" and how much warning
#: that needs scales with the bottle: a fifth of a 1.75 litre jug is several
#: drinks, and a fifth of a miniature is not worth walking for.
LOW_FRACTION = 0.15

#: At or under this many millilitres, a vessel reads as out.
#:
#: Near zero rather than zero, because a pump draws air before a vessel is
#: truly empty -- the dregs a tube cannot reach are a property of the vessel
#: and the tubing, not of how big the bottle is, so this one is absolute. It is
#: also comfortably under a standard pour, so a bottle is called out at about
#: the point it can no longer serve one.
#:
#: The two defaults collapse into each other on a small vessel: a fifth of a
#: 200 ml bottle is under this, so one goes straight from full to empty with no
#: warning in between. That is the case the per-vessel figures exist for.
OUT_ML = 30


def measured(vessel):
    """How big this vessel is, or None for one nobody has measured.

    The one place the column is read, so "unmeasured" is decided once. A 0
    counts as unmeasured too: it is what the column held before it could be
    null, and a vessel that genuinely holds nothing is not a thing.
    """
    if vessel is None:
        return None
    size = vessel.capacity_ml
    return float(size) if size else None


def _sensors_on():
    """Tolerating options not being loaded, as the pour path does."""
    return bool(getattr(getattr(app, 'options', None),
                        'use_liquid_level_sensors', False))


def counting(dispenser):
    """The vessel whose count decides this pump's level, or None.

    Needs a vessel with a size on it, and the sensors off. A vessel nobody
    has measured is a label and a tag; there is nothing to count down from, and
    guessing at one would be worse than not knowing.
    """
    if _sensors_on() or dispenser is None or not dispenser.vessel_id:
        return None
    vessel = db.session.get(Vessel, dispenser.vessel_id)
    if measured(vessel) is None:
        return None
    return vessel


def trusted(dispenser):
    """Whether anything at all knows this pump's level.

    False is the ordinary answer on a machine with no sensors and no tagged
    bottles, and it is what keeps every reader below behaving as it always did.
    """
    return _sensors_on() or counting(dispenser) is not None


def state_of(dispenser):
    """What this pump's level means to a caller, or OK when nothing knows.

    The one question every reader should be asking. `level_state` on its own is
    a number that may be a real reading, a reading from whenever the sensors
    were last on, or a count -- and the readers used to tell those apart by
    checking `use_liquid_level_sensors` themselves, which no longer covers it.

    Worked out from the count rather than read back off the column, where the
    count is what decides. The column is a copy kept fresh by `drew` for the
    screens that show it, and a copy has a moment where it is wrong: a vessel
    whose size was corrected on the dispensers page, or one restored from a
    backup, would otherwise go on claiming to be full until the next pour
    happened to refresh it. There is nothing to be gained by asking the older
    of two numbers.
    """
    vessel = counting(dispenser)
    if vessel is not None:
        return level_for(vessel)
    if not _sensors_on():
        return LEVEL_OK
    return dispenser.level_state if dispenser.level_state is not None else LEVEL_OK


def thresholds(vessel):
    """Where this vessel reads low and where it reads empty, in ml.

    What the bar has said about this bottle, falling back to the house rules
    above. 0 on either means nobody has said, which is the ordinary case and
    is why the defaults exist at all.

    **`None, None` for a vessel nobody has measured**, rather than a pair of
    numbers. The low figure is a fraction of the capacity, so without one it
    came out as "reads low at 0 ml, reads empty at 30 ml" -- a confident
    answer about a vessel whose level is explicitly not tracked, published
    into every listing. `level_for` never saw it because it bails on an
    unmeasured vessel first; the screens did.
    """
    capacity = measured(vessel)
    if capacity is None:
        return None, None
    low = float(vessel.low_ml or 0) or capacity * LOW_FRACTION
    out = float(vessel.out_ml or 0) or OUT_ML
    return low, out


def level_for(vessel):
    """What is left in this vessel, as the tri-state.

    OK for one nobody has measured: see the module docstring.

    Empty is checked first, so a bottle whose two figures have been set the
    wrong way round reads as empty rather than as low -- which is the safe
    direction to be wrong in, since the cost is a bottle fetched early and the
    other way round is a pump sucking air.
    """
    if measured(vessel) is None:
        return LEVEL_OK
    left = float(vessel.remaining_ml or 0)
    low, out = thresholds(vessel)
    if left <= out:
        return LEVEL_OUT
    if left <= low:
        return LEVEL_LOW
    return LEVEL_OK


#: What each state is called in a message to a person.
_CALLED = {LEVEL_OUT: 'empty', LEVEL_LOW: 'running low', LEVEL_OK: 'full again'}


def announce(dispenser, was):
    """Say that a bottle has changed state, if the bar asked to be told.

    The one thing about a drinks machine nobody is there to see. A bar runs
    unattended in the corner of a room, the gin goes, and the first anybody
    knows is a guest standing in front of a menu that has quietly shrunk.

    Only a change, and only downwards. A pump that is still low after the next
    pour is still low, and a bar told so after every drink stops reading any of
    them; a bottle coming back to full is somebody having just refilled it,
    which they already know because they did it.

    Never raises and never waits: this is called from the pour path, and a
    drink must not take thirty seconds because somebody's mail provider is
    having a bad evening. See mail.send_quietly.
    """
    # Imported here rather than at the top: mail reads the options off `app`,
    # which this module is imported into the middle of building.
    from bartendro import mail
    from bartendro.model.ingredient import Ingredient

    now = dispenser.level_state
    if now == was or now not in (LEVEL_OUT, LEVEL_LOW):
        return
    # Low after out is a bottle being refilled by halves, not news.
    if was == LEVEL_OUT:
        return

    where = mail.notice_address()
    if not where or not mail.configured():
        return

    ingredient = (db.session.get(Ingredient, dispenser.ingredient_id)
                  if dispenser.ingredient_id else None)
    what = (ingredient.name if ingredient else '') or 'The bottle'
    said = _CALLED.get(now, 'changed')

    mail.send_quietly(
        where,
        "%s is %s" % (what, said),
        "Pump %d is %s.\n\n"
        "This is counted rather than measured: the machine knows how much the "
        "bottle held and how much it has poured since it was last refilled. "
        "Tell it about a refill on the Dispensers tab and the count starts "
        "again.\n" % (dispenser.id or 0, said))


def drew(amounts):
    """Liquid left these pumps. Take it off the count, and say what that means.

    `amounts` is {dispenser_id: ml}, which is what a pour knows once the mixer
    has said which pump served each ingredient.

    Only what was measured. A drink, a shot and a test dispense all know their
    millilitres exactly; a pump run by hand from the dispensers page does not,
    and a cleaning cycle pushes water through a line whose bottle may not even
    be attached. Both are left alone deliberately -- a count that is quietly
    slightly high is a great deal better than one carrying an invented number,
    and both of those acts happen while somebody is stocking the machine, which
    ends in a refill that resets it anyway.

    `level_state` moves only where the count is what decides it. With the
    sensors on the next sweep is the authority and writing here would be a
    guess arguing with a reading.
    """
    if not amounts:
        return

    changed = False
    for dispenser_id, ml in amounts.items():
        if not dispenser_id or not ml or ml <= 0:
            continue
        dispenser = db.session.get(Dispenser, dispenser_id)
        if dispenser is None or not dispenser.vessel_id:
            continue
        vessel = db.session.get(Vessel, dispenser.vessel_id)
        if measured(vessel) is None:
            continue

        # Floored rather than allowed to go negative. A vessel that has poured
        # more than it held is one somebody topped up without saying so, and
        # the honest reading of that is "empty", not "minus 200 ml".
        vessel.remaining_ml = max(0.0, float(vessel.remaining_ml or 0) - float(ml))
        if not _sensors_on():
            was = dispenser.level_state
            dispenser.level_state = level_for(vessel)
            # Only where the count is what decided it. With the sensors on the
            # sweep is the authority, and a notice sent from a number that is
            # about to be overruled by a reading is a notice about nothing.
            announce(dispenser, was)
        changed = True

    if changed:
        db.session.commit()
