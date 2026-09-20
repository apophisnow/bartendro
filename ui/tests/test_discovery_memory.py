"""Taking a machine back up without power cycling it.

The dispenser boards answer the discovery probe only between powering on and
being told to stop, so the second open() of a session -- a Reset, a restart,
a deploy -- comes back empty even though every pump is still there and still
working. Treating that as "no dispensers" is what made one NAKed packet cost
a power cycle.

Each board keeps its id in EEPROM, and the firmware replies to a packet only
when the id in it is its own, so the map from the last run can be picked up
again and checked pump by pump rather than believed.
"""

import pytest

from bartendro.router import driver as driver_mod


class FakeSerial:
    def __init__(self, *args, **kwargs):
        self.timeout = kwargs.get("timeout", 0)

    def write(self, data):
        return len(data)

    def read(self, n=1):
        return b""

    def flushInput(self):
        pass

    def flushOutput(self):
        pass

    def close(self):
        pass


class FakeSelect:
    def __init__(self, *args, **kwargs):
        pass

    def open(self):
        pass

    def reset(self):
        pass

    def select(self, port):
        pass

    def sync(self, state):
        pass


class FakeStatusLED:
    def __init__(self, *args, **kwargs):
        pass

    def set_color(self, r, g, b):
        pass

    def swap_blue_green(self):
        pass


@pytest.fixture
def drv(monkeypatch, tmp_path):
    """A driver whose hardware is all stubs, so open() runs end to end."""
    monkeypatch.setattr(driver_mod.serial, "Serial", FakeSerial)
    monkeypatch.setattr(driver_mod.dispenser_select, "DispenserSelect", FakeSelect)

    from bartendro.router import status_led
    monkeypatch.setattr(status_led, "StatusLED", FakeStatusLED)

    # Nothing should actually be waited for.
    monkeypatch.setattr(driver_mod, "DISCOVERY_SETTLE", (0.0,))
    monkeypatch.setattr(driver_mod, "sleep", lambda *a: None)
    monkeypatch.setattr(driver_mod, "DISPENSER_MAP_FILE", str(tmp_path / "dispensers.json"))

    d = driver_mod.RouterDriver("/dev/null", software_only=False)
    # _finish_discovery pings the chain for a version and lights the LEDs.
    monkeypatch.setattr(d, "ask_dispenser_version", lambda disp: 3)
    monkeypatch.setattr(d, "led_idle", lambda: True)
    monkeypatch.setattr(d, "_send_packet8", lambda *a, **k: True)

    # Which pumps are really there, by port. Every remembered pump answers
    # unless a test says otherwise.
    #
    # Stubbed at `answers` and not at `ping`, because a ping cannot tell the
    # difference: it is acked by a single 0x00 and an empty port reads as
    # zeros, so it says yes to everybody. `answers` makes the pump produce a
    # packet. Anything here that stubs the weaker one is testing a check the
    # machine no longer makes -- see test_pump_presence.py.
    d.answering = None
    d.pinged = []

    def answers(port):
        d.pinged.append(port)
        return d.answering is None or port in d.answering

    d.answers = answers

    def refuse(port):
        raise AssertionError(
            "discovery asked ping whether pump %d is there; it proves nothing" % port)

    d.ping = refuse
    return d


def _found(d, ports):
    """Make the next _discover() report dispensers on these ports."""
    def fake_discover():
        d.dispenser_ids = [-1] * driver_mod.MAX_DISPENSERS
        d.num_dispensers = 0
        d.num_found = 0
        for port in ports:
            d.dispenser_ids[port] = 0xA0 + port
            d.num_found += 1
            d.num_dispensers = port + 1
    d._discover = fake_discover


def test_first_discovery_records_what_answered(drv):
    _found(drv, [0, 1, 3])
    drv.open()

    assert drv.found() == 3
    # Four positions, the third of them empty -- not three in a row.
    assert drv.count() == 4
    assert [drv.has_dispenser(i) for i in range(4)] == [True, True, False, True]


def test_a_dispenser_is_addressed_by_its_place_in_the_chain(drv):
    """The fourth bottle is the fourth pump, whatever is missing before it."""
    _found(drv, [0, 1, 3])
    drv.open()

    assert drv.dispenser_ids[3] == 0xA3
    assert drv.dispenser_ids[2] == -1


def test_a_silent_reopen_takes_the_same_machine_back_up(drv):
    _found(drv, [0, 1, 3])
    drv.open()

    # The boards have not lost power; they have simply stopped announcing.
    _found(drv, [])
    drv.reset()

    assert drv.found() == 3
    assert drv.count() == 4
    assert drv.dispenser_ids[:4] == [0xA0, 0xA1, -1, 0xA3]


def test_taking_it_back_up_asks_each_pump_rather_than_assuming(drv):
    _found(drv, [0, 1, 3])
    drv.open()

    _found(drv, [])
    drv.pinged = []
    drv.reset()

    assert drv.pinged == [0, 1, 3]


def test_a_pump_that_no_longer_answers_is_not_taken_back_up(drv):
    """Unplugged between runs: the map is stale for that one, and it shows."""
    _found(drv, [0, 1, 3])
    drv.open()

    _found(drv, [])
    drv.answering = {0, 3}
    drv.reset()

    assert drv.found() == 2
    assert drv.dispenser_ids[:4] == [0xA0, -1, -1, 0xA3]
    assert not drv.has_dispenser(1)


def test_a_new_process_reads_the_map_off_disk(drv, monkeypatch):
    """A restart or a deploy is a new process with nothing in memory."""
    _found(drv, [0, 1, 3])
    drv.open()

    fresh = driver_mod.RouterDriver("/dev/null", software_only=False)
    monkeypatch.setattr(fresh, "ask_dispenser_version", lambda disp: 3)
    monkeypatch.setattr(fresh, "led_idle", lambda: True)
    monkeypatch.setattr(fresh, "_send_packet8", lambda *a, **k: True)
    fresh.ping = lambda port: True
    _found(fresh, [])
    fresh.open()

    assert fresh.found() == 3
    assert fresh.dispenser_ids[:4] == [0xA0, 0xA1, -1, 0xA3]


def test_silent_first_discovery_still_reports_an_empty_machine(drv):
    """With nothing remembered there is nothing to take up, and saying so matters."""
    _found(drv, [])
    drv.open()

    assert drv.count() == 0
    assert drv.found() == 0


def test_a_pump_removed_between_runs_drops_out_of_the_map(drv):
    """Power cycled with a pump pulled: it neither announces nor answers."""
    _found(drv, [0, 1, 3])
    drv.open()

    drv.pinged = []
    _found(drv, [0, 1])
    drv.answering = {0, 1}
    drv.reset()

    assert drv.count() == 2
    assert drv.found() == 2
    assert drv.dispenser_ids[:4] == [0xA0, 0xA1, -1, -1]
    # It was asked, more than once, before being written off.
    assert drv.pinged.count(3) == driver_mod.ADOPT_PING_TRIES


def test_one_pump_answering_does_not_lose_the_other_fourteen(drv):
    """Plug a pump back in and restart: it is the only one still announcing."""
    _found(drv, [0, 1, 3])
    drv.open()

    # Port 2 was plugged in and has just powered on, so it announces itself.
    # The three already running say nothing, as they always do after the first
    # discovery of a session.
    drv.pinged = []
    _found(drv, [2])
    drv.reset()

    assert drv.found() == 4
    assert drv.dispenser_ids[:4] == [0xA0, 0xA1, 0xA2, 0xA3]
    # The one that announced is confirmed once; the silent three are taken
    # back up from the map.
    assert drv.pinged == [2, 0, 1, 3]


def test_the_map_grows_to_include_the_pump_that_was_plugged_back_in(drv, monkeypatch):
    _found(drv, [0, 1, 3])
    drv.open()
    _found(drv, [2])
    drv.reset()

    fresh = driver_mod.RouterDriver("/dev/null", software_only=False)
    monkeypatch.setattr(fresh, "ask_dispenser_version", lambda disp: 3)
    monkeypatch.setattr(fresh, "led_idle", lambda: True)
    monkeypatch.setattr(fresh, "_send_packet8", lambda *a, **k: True)
    fresh.ping = lambda port: True
    _found(fresh, [])
    fresh.open()

    assert fresh.found() == 4


def test_a_dropped_answer_does_not_write_off_a_working_pump(drv):
    """One lost packet on a noisy line used to cost a pump for the session."""
    _found(drv, [0, 1])
    drv.open()

    answered = {"0": 0}

    def flaky(port):
        drv.pinged.append(port)
        if port == 0:
            answered["0"] += 1
            return answered["0"] > 1      # misses once, then answers
        return True

    drv.answers = flaky
    _found(drv, [])
    drv.reset()

    assert drv.found() == 2
    assert drv.has_dispenser(0)


# --- an id the probe read but no pump will answer to -------------------------
#
# On a marginal cable the probe can return the same wrong byte three times
# running, which is all the consistency check asks for. The machine then counts
# a dispenser it cannot address, and offers drinks it has no way to pour.

def test_an_id_no_pump_answers_to_is_not_counted(drv):
    _found(drv, [0, 1, 3])
    drv.answering = {1, 3}          # port 0's id was misread
    drv.open()

    assert drv.found() == 2
    assert not drv.has_dispenser(0)
    assert drv.dispenser_ids[0] == -1


def test_a_misread_id_does_not_overwrite_the_one_that_worked(drv, monkeypatch):
    """One bad boot must not lose what a good boot learned."""
    _found(drv, [0, 1])
    drv.open()                       # both confirmed, both remembered

    # A later start misreads port 0 and cannot confirm it.
    def misread():
        drv.dispenser_ids = [-1] * driver_mod.MAX_DISPENSERS
        drv.dispenser_ids[0] = 0xD2
        drv.dispenser_ids[1] = 0xA1
        drv.num_found = 2
        drv.num_dispensers = 2
    drv._discover = misread
    drv.answering = {1}
    drv.reset()

    fresh = driver_mod.RouterDriver("/dev/null", software_only=False)
    monkeypatch.setattr(fresh, "ask_dispenser_version", lambda disp: 3)
    monkeypatch.setattr(fresh, "led_idle", lambda: True)
    monkeypatch.setattr(fresh, "_send_packet8", lambda *a, **k: True)
    fresh.ping = lambda port: True
    _found(fresh, [])
    fresh.open()

    # The good id is still on file, not the byte that could not be confirmed.
    assert fresh.dispenser_ids[0] == 0xA0


# --- what firmware are the pumps running -----------------------------------
#
# There used to be two methods of this name, and the second quietly replaced
# the first. Every caller got the cached default, nothing ever asked the
# hardware, and the machine reported "version 2" on every startup of its life
# with no pump ever consulted.

def test_the_version_is_asked_of_a_pump_rather_than_assumed(drv, monkeypatch):
    asked = []

    def answer(disp):
        asked.append(disp)
        return 4

    monkeypatch.setattr(drv, "ask_dispenser_version", answer)
    _found(drv, [0, 1, 2])
    drv.open()

    assert asked, "nobody was asked"
    assert drv.get_dispenser_version() == 4


def test_the_pump_asked_is_one_that_is_actually_there(drv, monkeypatch):
    """Position one on a chain with a gap at the front is a port with nothing
    behind it, and asking it can only ever time out."""
    asked = []
    monkeypatch.setattr(drv, "ask_dispenser_version",
                        lambda disp: asked.append(disp) or 4)
    _found(drv, [2, 3])
    drv.open()

    assert asked == [2]


def test_a_pump_that_will_not_say_falls_back_rather_than_failing(drv, monkeypatch):
    monkeypatch.setattr(drv, "ask_dispenser_version", lambda disp: -1)
    _found(drv, [0, 1])
    drv.open()

    assert drv.get_dispenser_version() == driver_mod.DISPENSER_DEFAULT_VERSION
