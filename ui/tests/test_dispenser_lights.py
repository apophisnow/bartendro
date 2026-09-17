# -*- coding: utf-8 -*-
"""What the pumps' lights are told, and how.

Three things use the LEDs now. Stock is what a pump shows when there is nothing
to say -- the animations the firmware ships with. The error flash is what one
shows when it is empty or faulted, which is the only thing the lights say on
their own. And pointing is somebody asking which of fifteen identical pumps is
the one on screen: everything else goes dark for twenty seconds.

There used to be a fourth: a colour stored per pump, chosen on the settings
page and repeated as a badge on the menu. It went, and 0028 says why. Most of
what is here is the wire protocol underneath all of it, which is unchanged --
a board keeps its animations in a table, hands out segments from a pool it
never takes back, and goes on showing what it was last started with until
something starts it again. Every one of those is a way to send a light nobody
sees.
"""
import threading

import pytest

from bartendro import db
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient
from bartendro.router import driver as driver_module


class FakeDriver:
    """Records packets instead of sending them, and never claims hardware."""

    def __init__(self):
        self.sent = []
        self.software_only = False
        # Every state the sync line was put into, in order.
        self.sync_states = []

    def _send_packet8(self, dest, type, val0, val1=0, val2=0, val3=0):
        self.sent.append((dest, type, val0, val1, val2, val3))
        return True

    def sync(self, state):
        """Stands in for the router board, which drives the sync line."""
        self.sync_states.append(state)


def told(fake):
    """Which pumps were spoken to, ignoring anything broadcast to all of them."""
    return {dest for dest, *_ in fake.sent if dest != driver_module.DEST_BROADCAST}


def broadcasts(fake):
    """The types of the packets sent to every pump at once, in order."""
    return [type for dest, type, *_ in fake.sent
            if dest == driver_module.DEST_BROADCAST]


def make_driver():
    bot = driver_module.RouterDriver.__new__(driver_module.RouterDriver)
    fake = FakeDriver()
    bot.software_only = False
    bot._send_packet8 = fake._send_packet8
    # The real thing sets these up in __init__, which __new__ skips.
    bot.bus = threading.RLock()
    bot._sync_depth = 0
    bot.led_showing = {}
    bot.led_segments_used = {}
    bot.faulted = set()
    bot.dispenser_select = fake
    return bot, fake


# --- what goes down the wire ----------------------------------------------

def test_a_colour_becomes_two_patterns_on_one_pump(tree):
    bot, fake = make_driver()
    assert bot.set_dispenser_color(3, 0, 180, 180) is True

    # Every packet addressed to that pump and nothing else.
    assert {dest for dest, *_ in fake.sent} == {3}

    kinds = [type for _, type, *_ in fake.sent]
    assert kinds == [
        driver_module.PACKET_PATTERN_DEFINE,
        driver_module.PACKET_PATTERN_ADD_SEGMENT,
        driver_module.PACKET_PATTERN_FINISH,
        driver_module.PACKET_PATTERN_DEFINE,
        driver_module.PACKET_PATTERN_ADD_SEGMENT,
        driver_module.PACKET_PATTERN_ADD_SEGMENT,
        driver_module.PACKET_PATTERN_FINISH,
    ]


def test_idle_is_one_segment_and_dispense_breathes(tree):
    bot, fake = make_driver()
    bot.set_dispenser_color(0, 0, 180, 180)

    defines = [p for p in fake.sent if p[1] == driver_module.PACKET_PATTERN_DEFINE]
    assert [p[2] for p in defines] == [driver_module.LED_PATTERN_IDLE,
                                       driver_module.LED_PATTERN_DISPENSE]

    segments = [p for p in fake.sent if p[1] == driver_module.PACKET_PATTERN_ADD_SEGMENT]
    assert [(p[2], p[3], p[4]) for p in segments] == [
        (0, 180, 180),          # idle, held
        (0, 180, 180),          # dispense, bright
        (0, 54, 54),            # dispense, dimmed to 30%
    ]


def test_a_held_segment_never_uses_the_firmware_s_sentinel(tree):
    """255 means "not started" to the animation, so a step count cannot be it."""
    bot, fake = make_driver()
    bot.set_dispenser_color(0, 255, 255, 255)
    assert all(p[5] < 255 for p in fake.sent if p[1] == driver_module.PACKET_PATTERN_ADD_SEGMENT)


def test_an_impossible_pattern_slot_is_refused_here(tree):
    """The firmware's own range check reads the wrong variable and lets it
    through, which then writes past the end of a five-entry table."""
    bot, _ = make_driver()
    with pytest.raises(ValueError):
        bot.set_dispenser_pattern(0, 9, [((1, 2, 3), 10)])
    with pytest.raises(ValueError):
        bot.set_dispenser_pattern(0, -1, [((1, 2, 3), 10)])


def test_a_pattern_needs_segments_and_not_too_many(tree):
    bot, _ = make_driver()
    with pytest.raises(ValueError):
        bot.set_dispenser_pattern(0, 0, [])
    with pytest.raises(ValueError):
        bot.set_dispenser_pattern(0, 0, [((1, 1, 1), 1)] * 33)


def test_a_failed_upload_still_finishes_so_the_board_is_not_left_waiting(tree):
    """A define that is never finished makes the board refuse the next one."""
    bot, fake = make_driver()
    calls = {'n': 0}

    def flaky(dest, type, val0, val1=0, val2=0, val3=0):
        calls['n'] += 1
        fake.sent.append((dest, type, val0, val1, val2, val3))
        return not (type == driver_module.PACKET_PATTERN_ADD_SEGMENT)

    bot._send_packet8 = flaky
    assert bot.set_dispenser_pattern(0, 0, [((1, 2, 3), 10)]) is False
    assert fake.sent[-1][1] == driver_module.PACKET_PATTERN_FINISH


def test_the_stock_patterns_are_the_ones_the_firmware_ships():
    """Copied out of led.c. If they drift, a pump put back is put back wrong."""
    assert driver_module.STOCK_IDLE == [((255, 0, 0), 100), ((0, 255, 0), 100),
                                        ((0, 0, 255), 100)]
    assert driver_module.STOCK_DISPENSE == [((255, 0, 0), 50), ((0, 0, 255), 50)]


# --- through the endpoint --------------------------------------------------

@pytest.fixture
def stocked(tree, options, globals_stub, client, monkeypatch):
    from bartendro import app

    for number, ingredient_id in ((1, 3), (2, 11)):
        d = Dispenser(db.session.get(Ingredient, ingredient_id))
        d.id = number
        d.level_state = 1  # or the sensors call it empty and nothing resolves
        db.session.add(d)
    db.session.commit()

    bot, fake = make_driver()
    monkeypatch.setattr(app, 'driver', bot, raising=False)
    return client, fake


# --- what a pump shows when there is nothing to say -------------------------

def test_a_board_just_found_is_left_alone(stocked):
    """It is already showing what it came with, and every segment sent is
    taken from a pool of thirty-two it never hands back."""
    from bartendro.view.ws.dispenser import show_dispenser_lights

    _client, fake = stocked
    show_dispenser_lights()
    assert told(fake) == set()


def test_nothing_is_said_twice_when_nothing_has_changed(stocked):
    """Same budget, and the automatic relights run after every pour."""
    from bartendro.view.ws.dispenser import show_dispenser_lights

    _client, fake = stocked
    show_dispenser_lights(force=True)
    fake.sent.clear()

    show_dispenser_lights()
    assert told(fake) == set()


def test_the_button_tells_pumps_that_are_believed_to_know_already(stocked):
    """The pumps can be power cycled without the server hearing about it.

    That is what the button is for, so a memory of what they were last told is
    exactly the wrong thing to consult.
    """
    from bartendro import app

    client, fake = stocked
    app.driver.mark_faulted(0, "stuck mid-dispense")
    client.post('/ws/dispensers/leds')
    fake.sent.clear()

    assert client.post('/ws/dispensers/leds').get_json() == {'lit': 1}
    assert 0 in told(fake)


def test_a_pump_put_back_to_stock_is_not_counted_as_lit(stocked):
    """The number goes to somebody who just pressed the button. Putting a pump
    back to what it came with is work done, and it is not a pump lit."""
    client, _fake = stocked
    assert client.post('/ws/dispensers/leds').get_json() == {'lit': 0}


def test_uploading_is_followed_by_the_command_that_starts_it(stocked):
    """The bug this covers: every pattern went out, every packet was
    acknowledged, the count came back as the number of pumps, and not one
    light changed. A board keeps its animations in a table and the animation
    already playing holds the segments it was handed when it started."""
    from bartendro import app

    client, fake = stocked
    app.driver.mark_faulted(0, "stuck mid-dispense")
    fake.sent.clear()
    client.post('/ws/dispensers/leds')

    assert broadcasts(fake) == [driver_module.PACKET_LED_IDLE]

    # And after the uploads, not before, or it starts the old ones again.
    last_upload = max(i for i, (dest, *_) in enumerate(fake.sent)
                      if dest != driver_module.DEST_BROADCAST)
    idle = fake.sent.index((driver_module.DEST_BROADCAST,
                            driver_module.PACKET_LED_IDLE, 0, 0, 0, 0))
    assert idle > last_upload


# --- a pump in trouble ------------------------------------------------------

def test_a_faulty_pump_flashes(stocked):
    from bartendro import app

    client, fake = stocked
    app.driver.mark_faulted(0, "stuck mid-dispense")
    fake.sent.clear()
    client.post('/ws/dispensers/leds')

    reds = [(val0, val1, val2, val3) for dest, type, val0, val1, val2, val3 in fake.sent
            if dest == 0 and type == driver_module.PACKET_PATTERN_ADD_SEGMENT]
    assert reds == [(255, 0, 0, 49), (255, 0, 0, 0), (0, 0, 0, 49), (0, 0, 0, 0)] * 2


def test_the_flash_is_a_flash_and_not_a_pulse():
    """A segment fades towards the next one over its own length, so red
    followed by black is a slow dim. The zero-length segments in between are
    what make it read as an alarm from across a room."""
    colours = [colour for colour, _steps in driver_module.ERROR_FLASH]
    assert colours == [(255, 0, 0), (255, 0, 0), (0, 0, 0), (0, 0, 0)]


def test_the_flash_lasts_a_second():
    """A tick is 10.24 ms -- the router toggles the sync line every 1.024 ms
    and the boards step every tenth edge -- so a second is a hundred ticks."""
    ticks = sum(max(steps, 1) for _colour, steps in driver_module.ERROR_FLASH)
    assert ticks == 100
    assert abs(ticks * 0.01024 - 1.0) < 0.05


def test_a_pump_that_works_again_goes_back_to_stock(stocked):
    """Sending nothing is not the same as putting it back. There is no packet
    that says "forget what I told you" -- a definition replaces what is in the
    slot -- so a pump that was flashing goes on flashing until somebody sends
    it the originals."""
    from bartendro import app

    client, fake = stocked
    app.driver.mark_faulted(0, "stuck mid-dispense")
    client.post('/ws/dispensers/leds')
    fake.sent.clear()

    app.driver.clear_fault(0)
    client.post('/ws/dispensers/leds')

    segments = [(v0, v1, v2, v3) for dest, type, v0, v1, v2, v3 in fake.sent
                if dest == 0 and type == driver_module.PACKET_PATTERN_ADD_SEGMENT]
    assert segments == [(r, g, b, steps) for (r, g, b), steps
                        in driver_module.STOCK_IDLE + driver_module.STOCK_DISPENSE]


def test_giving_up_on_one_pump_does_not_stop_the_rest(stocked):
    from bartendro import app

    client, fake = stocked
    app.driver.mark_faulted(0, "stuck mid-dispense")
    app.driver.mark_faulted(1, "also stuck")
    fake.sent.clear()

    def deaf_to_one(dest, type, val0, val1=0, val2=0, val3=0):
        fake.sent.append((dest, type, val0, val1, val2, val3))
        return not (dest == 0 and type == driver_module.PACKET_PATTERN_FINISH)

    app.driver._send_packet8 = deaf_to_one
    assert client.post('/ws/dispensers/leds').get_json() == {'lit': 1}
    assert 1 in told(fake), "the pump that answered still got its flash"


# --- which one of these is pump 5? ------------------------------------------
#
# Asked and answered in the same moment, which is the whole argument for it
# over the stored colours it replaced: nothing to remember, nothing to go stale
# when a bottle moves, and nothing to restore after a power cycle.

def point(client, dispenser_id):
    return client.post('/ws/dispensers/%d/point' % dispenser_id)


def segments_for(fake, dest):
    return [(v0, v1, v2) for d, type, v0, v1, v2, _v3 in fake.sent
            if d == dest and type == driver_module.PACKET_PATTERN_ADD_SEGMENT]


def test_the_one_being_pointed_at_is_the_only_one_lit(stocked):
    client, fake = stocked
    assert point(client, 2).status_code == 200

    # Dispenser 2 is index 1 on the bus. White in the idle segment; the
    # dispense pattern carries a dimmed copy of whatever it was given, which
    # is why this is not an equality.
    assert (255, 255, 255) in segments_for(fake, 1)
    # Dimming black leaves black, so the dark ones are exactly that.
    assert set(segments_for(fake, 0)) == {(0, 0, 0)}


def test_darkness_is_what_makes_it_obvious(stocked):
    """Dimming the rest would leave fifteen lit pumps and one lit slightly
    more, which is the problem the colours had."""
    client, fake = stocked
    point(client, 1)

    assert set(segments_for(fake, 1)) == {(0, 0, 0)}


def test_the_uploads_are_followed_by_the_command_that_starts_them(stocked):
    client, fake = stocked
    point(client, 1)

    assert broadcasts(fake) == [driver_module.PACKET_LED_IDLE]


def test_it_says_how_long_the_rest_stays_dark(stocked):
    """So the screen can say so rather than leaving somebody wondering whether
    they have broken the bar."""
    from bartendro.view.ws.dispenser import POINT_SECONDS

    client, _fake = stocked
    assert point(client, 1).get_json() == {'dispenser_id': 1,
                                           'seconds': POINT_SECONDS}


def test_the_lights_come_back_on_their_own(stocked):
    """The one thing this must not do is leave a working machine looking
    broken, so the restore is the machine's and not the browser's -- a locked
    screen or a closed tab cannot strand it."""
    from bartendro.view.ws.dispenser import point_at_dispenser

    _client, fake = stocked
    point_at_dispenser(1, seconds=1)
    fake.sent.clear()

    _wait_for_the_lights_back(fake)
    assert set(segments_for(fake, 0)) == {
        colour for colour, _steps in
        driver_module.STOCK_IDLE + driver_module.STOCK_DISPENSE}


def _wait_for_the_lights_back(fake, timeout=5.0):
    """The restore runs on a timer thread, so this is the one place a test has
    to wait for something rather than assert on it."""
    import time

    deadline = time.time() + timeout
    while time.time() < deadline:
        if fake.sent:
            time.sleep(0.05)     # let the whole burst land, not the first packet
            return
        time.sleep(0.02)
    raise AssertionError("the lights never came back")


def test_pointing_at_a_second_pump_calls_off_the_first_restore(stocked):
    """One machine, one set of lights, one timer. Two would race to put the
    bar back and the loser would undo the winner."""
    from bartendro.view.ws.dispenser import _pointing, point_at_dispenser

    client, _fake = stocked
    point_at_dispenser(1, seconds=30)
    first = _pointing['timer']

    point(client, 2)
    assert first is not _pointing['timer']
    assert not first.is_alive() or first.finished.is_set()


def test_a_pump_that_is_not_there_is_refused(stocked):
    client, fake = stocked
    assert point(client, 99).status_code == 400
    assert fake.sent == [], "and the bar is not left dark for a typo"


def test_an_unreachable_pump_does_not_make_it_an_error(stocked):
    """The lights are decoration over a machine that pours either way."""
    from bartendro import app

    client, _fake = stocked

    def broken(*args, **kwargs):
        raise IOError("no such device")

    app.driver.show_dispenser = broken
    assert point(client, 1).status_code == 200


# --- the segment budget, and closing a definition --------------------------

def test_a_board_with_no_room_left_is_not_sent_a_pattern_anyway(caplog):
    """The pool of custom segments is a budget for the life of a board: the
    firmware hands them out and never takes any back. An add that does not fit
    is dropped and the pattern is finished short, and a pattern finished with
    nothing in it is a light playing whatever lies at that address -- so the
    refusal has to happen here, where somebody can read it."""
    bot, fake = make_driver()

    assert bot.set_dispenser_color(0, 1, 2, 3) is True
    bot.led_segments_used[0] = driver_module.MAX_PATTERN_SEGMENTS - 1
    fake.sent.clear()

    assert bot.set_dispenser_color(0, 4, 5, 6) is False
    assert any("no room left" in r.getMessage() for r in caplog.records)


def test_a_pump_that_is_spoken_to_spends_its_own_budget_only():
    bot, _fake = make_driver()
    bot.set_dispenser_color(0, 1, 2, 3)

    assert bot.led_segments_used == {0: 3}, "one idle segment and two breathing"


def test_the_sync_signal_stays_down_across_the_whole_colour():
    """A colour is two patterns. While the sync signal runs, every board
    bit-bangs its LED between the bytes of an arriving packet, so letting it
    back up in the gap between the two is the same problem in a smaller
    window."""
    bot, fake = make_driver()
    bot.set_dispenser_color(0, 1, 2, 3)

    assert fake.sync_states == [0, 1], "down once, up once"


def test_a_finish_that_is_not_acknowledged_is_sent_again():
    bot, fake = make_driver()
    answers = {'left': 2}

    def flaky(dest, type, val0, val1=0, val2=0, val3=0):
        fake.sent.append((dest, type, val0, val1, val2, val3))
        if type == driver_module.PACKET_PATTERN_FINISH and answers['left'] > 0:
            answers['left'] -= 1
            return False
        return True

    bot._send_packet8 = flaky
    assert bot.set_dispenser_pattern(0, 0, [((1, 2, 3), 10)]) is True

    finishes = [t for _d, t, *_ in fake.sent if t == driver_module.PACKET_PATTERN_FINISH]
    assert len(finishes) == 3, "two that went missing and the one that landed"


def test_a_pattern_that_was_never_closed_is_not_counted_as_sent(caplog):
    """Or the machine reports every pump lit while some of them are stuck."""
    bot, fake = make_driver()

    def never_finishes(dest, type, val0, val1=0, val2=0, val3=0):
        fake.sent.append((dest, type, val0, val1, val2, val3))
        return type != driver_module.PACKET_PATTERN_FINISH

    bot._send_packet8 = never_finishes
    assert bot.set_dispenser_pattern(0, 0, [((1, 2, 3), 10)]) is False

    tries = [t for _d, t, *_ in fake.sent if t == driver_module.PACKET_PATTERN_FINISH]
    assert len(tries) == driver_module.PATTERN_FINISH_TRIES
    assert any("power cycled" in r.getMessage() for r in caplog.records)


def test_an_upload_that_failed_is_tried_again_rather_than_believed():
    """Half of it may have landed, so the pump is in a state nobody can name.
    Recording that as the stock animations would read as "already right" and
    stop the next attempt going out at all."""
    bot, fake = make_driver()
    working = {'yes': False}

    def sometimes(dest, type, val0, val1=0, val2=0, val3=0):
        fake.sent.append((dest, type, val0, val1, val2, val3))
        return working['yes'] or type != driver_module.PACKET_PATTERN_ADD_SEGMENT

    bot._send_packet8 = sometimes

    # A colour first, so the pump is somewhere other than stock to begin with.
    working['yes'] = True
    assert bot.show_dispenser(0, (0, 180, 180)) is True

    # Now put it back, and lose the upload half way.
    working['yes'] = False
    assert bot.show_dispenser(0, driver_module.STOCK) is False
    fake.sent.clear()

    working['yes'] = True
    assert bot.show_dispenser(0, driver_module.STOCK) is True
    assert told(fake) == {0}, "the second attempt has to actually go out"
