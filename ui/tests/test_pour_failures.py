# -*- coding: utf-8 -*-
"""However a pour goes wrong, the pumps stop.

Between the first dispense command and the last pump reporting done, this code
is the only thing that knows a motor is turning. An error that leaves without
stopping them is a machine pouring onto the floor -- which is what happened: a
serial read failed mid-pour, the exception went out through the web request,
and the pumps ran until the power was pulled.
"""
import pytest

from bartendro import mixer as mixer_module
from bartendro.mixer import Mixer
from bartendro.error import BartendroBrokenError, BartendroCurrentSenseError


class StoppingDriver:
    """Records what it was told to run and to stop."""

    def __init__(self, fail_dispense=(), raise_on_check=None, answers=None, stuck=()):
        self.started = []
        # Pumps still counting an unfinished pour, as the pre-flight check
        # sees them. Everything else answers "not dispensing" before it runs.
        self._stuck = set(stuck)
        self.stopped = []
        self.emergency = []
        self._fail_dispense = set(fail_dispense)
        self._raise_on_check = raise_on_check
        # (is_dispensing, over_current) to hand back, in order.
        self._answers = list(answers or [])
        # Pumps the machine has decided are not working, which is what the
        # flashing red light is driven from.
        self.faulted = set()

    def set_motor_direction(self, dispenser, direction):
        return True

    def dispense_ticks(self, dispenser, ticks, speed=255):
        self.started.append(dispenser)
        return dispenser not in self._fail_dispense

    def is_dispensing(self, dispenser):
        if not self.started:
            # The pre-flight check, before anything has been commanded.
            return (1, 0) if dispenser in self._stuck else (0, 0)
        if self._raise_on_check is not None:
            raise self._raise_on_check
        if self._answers:
            return self._answers.pop(0)
        return (0, 0)

    def stop(self, dispenser):
        self.stopped.append(dispenser)
        return True

    def emergency_stop(self, dispensers):
        self.emergency.extend(dispensers)
        for d in dispensers:
            self.stop(d)
        return True

    def mark_faulted(self, dispenser, why):
        if dispenser in self.faulted:
            return False
        self.faulted.add(dispenser)
        return True

    def clear_fault(self, dispenser):
        if dispenser not in self.faulted:
            return False
        self.faulted.discard(dispenser)
        return True

    def is_faulted(self, dispenser):
        return dispenser in self.faulted


@pytest.fixture(autouse=True)
def _options(options):
    """Pouring reads the turbo setting to choose a speed."""
    return options


def make_bot(driver):
    bot = Mixer.__new__(Mixer)
    bot.driver = driver
    return bot


def test_a_pour_that_works_stops_nothing_by_force():
    driver = StoppingDriver()
    make_bot(driver)._dispense_recipe({0: 44, 1: 60})

    assert driver.started == [0, 1]
    assert driver.emergency == []


def test_a_serial_error_mid_pour_stops_every_running_pump():
    """The exact failure that emptied a bottle onto the counter."""
    boom = IOError("device reports readiness to read but returned no data")
    driver = StoppingDriver(raise_on_check=boom)

    with pytest.raises(BartendroBrokenError):
        make_bot(driver)._dispense_recipe({0: 44, 1: 60})

    assert sorted(driver.emergency) == [0, 1]


def test_an_unexpected_error_becomes_one_the_state_machine_knows():
    """do_event only handles Bartendro's own errors; anything else sailed past."""
    driver = StoppingDriver(raise_on_check=IOError("boom"))

    with pytest.raises(BartendroBrokenError):
        make_bot(driver)._dispense_recipe({0: 44})


def test_a_dispense_whose_answer_was_lost_is_still_stopped():
    """A corrupted acknowledgement does not mean the motor did not start."""
    driver = StoppingDriver(fail_dispense=[1])

    with pytest.raises(BartendroBrokenError):
        make_bot(driver)._dispense_recipe({0: 44, 1: 60})

    # Both: the one that was running, and the one we cannot be sure about.
    assert sorted(driver.emergency) == [0, 1]


def test_a_pump_that_stops_answering_does_not_hang_the_machine():
    driver = StoppingDriver(answers=[(-1, -1)] * (mixer_module.MAX_UNANSWERED + 2))

    with pytest.raises(BartendroBrokenError):
        make_bot(driver)._dispense_recipe({0: 44})

    assert driver.emergency == [0]


def test_an_over_current_pump_is_stopped_too():
    """The error is the state machine's to translate; the stop is not optional."""
    driver = StoppingDriver(answers=[(1, 1)])

    with pytest.raises(BartendroCurrentSenseError):
        make_bot(driver)._dispense_recipe({0: 44})

    assert driver.emergency == [0]


# --- a pump that never reports finishing ------------------------------------
#
# The board stops its motor from the hall sensor's interrupt and from nowhere
# else, and the firmware has no timeout. A sensor that stops reporting means a
# pump that runs until the power is pulled, so the ceiling has to be here.

def test_a_pump_that_never_finishes_is_shut_off(monkeypatch):
    driver = StoppingDriver(answers=[(1, 0)] * 10000)
    clock = {"t": 0.0}
    monkeypatch.setattr(mixer_module, "time", lambda: clock["t"])
    monkeypatch.setattr(mixer_module, "sleep", lambda s: clock.__setitem__("t", clock["t"] + s))

    with pytest.raises(BartendroBrokenError, match="did not stop on its own"):
        make_bot(driver)._dispense_recipe({0: 44})

    assert driver.emergency == [0]


def test_the_ceiling_is_loose_enough_for_a_slow_pour(monkeypatch):
    """A pump running at the floor rate still finishes its drink."""
    ml = 44
    # Answers "still pouring" for as long as that would honestly take.
    slow = int(ml / mixer_module.MIN_ML_PER_SECOND / 0.1)
    driver = StoppingDriver(answers=[(1, 0)] * slow + [(0, 0)])
    clock = {"t": 0.0}
    monkeypatch.setattr(mixer_module, "time", lambda: clock["t"])
    monkeypatch.setattr(mixer_module, "sleep", lambda s: clock.__setitem__("t", clock["t"] + s))

    make_bot(driver)._dispense_recipe({0: ml})

    assert driver.emergency == []


def test_a_pump_that_cannot_be_asked_is_not_assumed_to_be_working(monkeypatch):
    """The failure that made a pour endless: silence read as "still pouring"."""
    from bartendro.router import driver as driver_mod

    bot = driver_mod.RouterDriver.__new__(driver_mod.RouterDriver)
    bot.software_only = False
    bot.bus = __import__("threading").RLock()
    bot.set_timeout = lambda t: None
    bot._send_packet8 = lambda *a, **k: False       # the line is not answering

    assert bot.is_dispensing(0) == (-1, -1)


# --- a pump left counting an unfinished pour --------------------------------
#
# The board clears its dispensing flag only when its tick target is reached or
# the current sense trips. Stopping the motor does neither, so a pump stopped
# part way through is left believing it is still pouring -- and it then
# ignores every dispense command while answering "still going" to every
# question. Only a power cycle clears it, so the pour has to say so.

from bartendro.error import BartendroCantPourError


def test_a_pump_still_counting_an_old_pour_refuses_the_drink():
    driver = StoppingDriver(stuck=[0])

    with pytest.raises(BartendroCantPourError, match="off and on"):
        make_bot(driver)._dispense_recipe({0: 44})

    # Nothing was started, so there is nothing to stop and no drink half made.
    assert driver.started == []
    assert driver.emergency == []


def test_the_refusal_names_the_pumps_at_fault():
    driver = StoppingDriver(stuck=[0, 2])

    with pytest.raises(BartendroCantPourError, match="Dispenser 1, 3"):
        make_bot(driver)._dispense_recipe({0: 44, 1: 20, 2: 10})


def test_a_ready_machine_is_not_held_up_by_the_check():
    driver = StoppingDriver()

    make_bot(driver)._dispense_recipe({0: 44, 1: 20})

    assert driver.started == [0, 1]


def test_a_healthy_pour_is_never_cut_short():
    """Against what this machine actually does: 10 ml/s turbo, 4.2 ml/s normal."""
    for ml, measured_seconds in [(10, 2.4), (19, 4.3), (44, 10.5), (1000, 238.0)]:
        allowed = mixer_module._dispense_deadline(ml)
        assert allowed > measured_seconds, \
            "%d ml takes %.1fs and is only allowed %.1fs" % (ml, measured_seconds, allowed)


def test_the_ceiling_never_exceeds_the_backstop():
    """Even a recipe at the per-ingredient limit is bounded in wall-clock time."""
    assert mixer_module._dispense_deadline(mixer_module.MAX_DISPENSE) \
        == mixer_module.MAX_POUR_SECONDS


def test_the_backstop_does_not_depend_on_the_tick_maths(monkeypatch):
    """It is the check on TICKS_PER_ML, so it cannot be computed from it."""
    before = mixer_module._dispense_deadline(500)
    monkeypatch.setattr(mixer_module, "TICKS_PER_ML", 27.8)   # ten times wrong
    assert mixer_module._dispense_deadline(500) == before


# --- which pump to go and look at ------------------------------------------
#
# A sentence about dispenser 7 reaches whoever pressed the button. The person
# holding a bottle in front of the machine gets the light instead, so the
# machine has to know which pumps it has given up on.

def test_a_pump_stopped_mid_dispense_is_marked_faulty():
    driver = StoppingDriver(raise_on_check=IOError("serial fell over"))
    with pytest.raises(BartendroBrokenError):
        make_bot(driver)._dispense_recipe({0: 44, 1: 60})

    assert driver.faulted == {0, 1}


def test_a_pump_still_counting_an_old_pour_is_marked_faulty():
    driver = StoppingDriver(stuck=(1,))
    with pytest.raises(BartendroCantPourError):
        make_bot(driver)._dispense_recipe({0: 44, 1: 60})

    assert driver.faulted == {1}, "and not the pump that was fine"


def test_a_pump_that_stops_answering_is_marked_faulty():
    driver = StoppingDriver(answers=[(-1, -1)] * (mixer_module.MAX_UNANSWERED + 2))
    with pytest.raises(BartendroBrokenError):
        make_bot(driver)._dispense_recipe({0: 44})

    assert driver.faulted == {0}


def test_a_pump_that_never_finishes_is_marked_faulty():
    driver = StoppingDriver(answers=[(1, 0)] * 400)
    with pytest.raises(BartendroBrokenError):
        make_bot(driver)._dispense_recipe({0: 1})

    assert driver.faulted == {0}


def test_a_pump_that_pours_is_not_faulty_any_more():
    driver = StoppingDriver()
    driver.mark_faulted(0, "from an earlier evening")
    make_bot(driver)._dispense_recipe({0: 44})

    assert driver.faulted == set()


def test_a_pour_that_works_marks_nobody():
    driver = StoppingDriver()
    make_bot(driver)._dispense_recipe({0: 44, 1: 60})

    assert driver.faulted == set()
