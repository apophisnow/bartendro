# -*- coding: utf-8 -*-
"""Giving each pump a colour of its own."""
import threading

import pytest

from bartendro import db
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient
from bartendro.router import driver as driver_module
from bartendro.view.ws.dispenser import parse_colour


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


# --- reading a colour ------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("#ff8000", (255, 128, 0)),
    ("ff8000", (255, 128, 0)),
    ("  #00B4B4 ", (0, 180, 180)),
    ("#fff", None),
    ("#gggggg", None),
    ("", None),
    (None, None),
])
def test_a_colour_is_read_or_refused(text, expected):
    assert parse_colour(text) == expected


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


def test_a_colour_is_saved_and_pushed_to_its_pump(stocked):
    client, fake = stocked
    res = client.post('/ws/dispensers/save', json=[{'id': 2, 'led_color': '#00b4b4'}])
    assert res.status_code == 200

    db.session.expire_all()
    assert db.session.get(Dispenser, 2).led_color == '#00b4b4'
    # Dispenser 2 is index 1 on the bus.
    assert told(fake) == {1}


def test_nonsense_is_refused_rather_than_stored(stocked):
    client, _ = stocked
    assert client.post('/ws/dispensers/save',
                       json=[{'id': 1, 'led_color': 'teal'}]).status_code == 400


def test_clearing_a_colour_puts_the_pump_back_the_way_it_came(stocked):
    """Sending nothing is not the same as putting it back. There is no packet
    that says "forget what I told you" -- a definition replaces what is in the
    slot -- so a pump whose colour was cleared goes on showing the cleared
    colour until somebody sends it the originals."""
    client, fake = stocked
    client.post('/ws/dispensers/save', json=[{'id': 1, 'led_color': '#ffffff'}])
    fake.sent.clear()

    client.post('/ws/dispensers/save', json=[{'id': 1, 'led_color': ''}])
    db.session.expire_all()
    assert db.session.get(Dispenser, 1).led_color == ''
    assert told(fake) == {0}

    segments = [(v0, v1, v2, v3) for dest, type, v0, v1, v2, v3 in fake.sent
                if dest == 0 and type == driver_module.PACKET_PATTERN_ADD_SEGMENT]
    assert segments == [(r, g, b, steps) for (r, g, b), steps
                        in driver_module.STOCK_IDLE + driver_module.STOCK_DISPENSE]


def test_a_pump_that_never_had_a_colour_is_left_alone(stocked):
    """A board just found is already showing what it came with, and every
    segment sent is taken from a pool of thirty-two it never hands back."""
    from bartendro.view.ws.dispenser import show_dispenser_lights

    client, fake = stocked
    show_dispenser_lights()
    assert told(fake) == set()


def test_the_stock_patterns_are_the_ones_the_firmware_ships():
    """Copied out of led.c. If they drift, a pump put back is put back wrong."""
    assert driver_module.STOCK_IDLE == [((255, 0, 0), 100), ((0, 255, 0), 100),
                                        ((0, 0, 255), 100)]
    assert driver_module.STOCK_DISPENSE == [((255, 0, 0), 50), ((0, 0, 255), 50)]


def test_saving_an_ingredient_still_leaves_the_colour_alone(stocked):
    client, _ = stocked
    client.post('/ws/dispensers/save', json=[{'id': 1, 'led_color': '#123456'}])
    client.post('/ws/dispensers/save', json=[{'id': 1, 'ingredient_id': 11}])

    db.session.expire_all()
    assert db.session.get(Dispenser, 1).led_color == '#123456'


def test_every_colour_can_be_pushed_again_after_a_restart(stocked):
    """The lights live in the pumps' own memory, and a power cycle forgets."""
    client, fake = stocked
    client.post('/ws/dispensers/save',
                json=[{'id': 1, 'led_color': '#111111'}, {'id': 2, 'led_color': '#222222'}])
    fake.sent.clear()

    res = client.post('/ws/dispensers/leds')
    assert res.get_json() == {'lit': 2}
    assert told(fake) == {0, 1}


def test_an_unreachable_pump_does_not_fail_the_save(stocked):
    client, _ = stocked
    from bartendro import app

    def broken(*args, **kwargs):
        raise IOError("no such device")

    app.driver.set_dispenser_color = broken
    assert client.post('/ws/dispensers/save',
                       json=[{'id': 1, 'led_color': '#abcdef'}]).status_code == 200
    db.session.expire_all()
    assert db.session.get(Dispenser, 1).led_color == '#abcdef'


# --- the colour reaches the menu -------------------------------------------

def test_a_drink_line_carries_the_colour_of_the_pump_that_will_turn(stocked):
    client, _ = stocked
    from bartendro.model.drink import Drink
    from bartendro.model.drink_ingredient import DrinkIngredient
    from bartendro.model.drink_name import DrinkName
    from bartendro.model.units import UNIT_ML

    client.post('/ws/dispensers/save', json=[{'id': 1, 'led_color': '#00b4b4'}])

    drink = Drink()
    drink.name = DrinkName('Neat', 'neat')
    drink.desc = ''
    drink.available = True
    drink.popular = False
    db.session.add(drink)
    db.session.flush()
    db.session.add(DrinkIngredient(drink=drink, ingredient=db.session.get(Ingredient, 3),
                                   value=60, unit=UNIT_ML))
    db.session.commit()

    line = client.get('/ws/drinks').get_json()[0]['ingredients'][0]
    assert line['led_color'] == '#00b4b4'


def test_a_line_nobody_pours_carries_no_colour(stocked):
    client, _ = stocked
    from bartendro.model.drink import Drink
    from bartendro.model.drink_ingredient import DrinkIngredient
    from bartendro.model.drink_name import DrinkName
    from bartendro.model.units import UNIT_ML

    drink = Drink()
    drink.name = DrinkName('Impossible', 'impossible')
    drink.desc = ''
    drink.available = True
    drink.popular = False
    db.session.add(drink)
    db.session.flush()
    db.session.add(DrinkIngredient(drink=drink, ingredient=db.session.get(Ingredient, 5),
                                   value=60, unit=UNIT_ML))
    db.session.commit()

    line = client.get('/ws/drinks').get_json()[0]['ingredients'][0]
    assert line['led_color'] == ''


# --- handing colours out ---------------------------------------------------

def assign(client, replace=False):
    return client.post('/ws/dispensers/leds/assign', json={'replace': replace})


def colours():
    db.session.expire_all()
    return {d.id: d.led_color for d in db.session.query(Dispenser).order_by(Dispenser.id).all()}


def test_every_pump_is_given_a_colour(stocked):
    client, fake = stocked
    assert assign(client).get_json() == {'assigned': 2}

    given = colours()
    assert all(given.values())
    assert len(set(given.values())) == 2, "and not the same one twice"
    assert told(fake) == {0, 1}, "both pumps told"


def test_a_colour_somebody_chose_is_left_alone(stocked):
    """Pressing this again because a pump was added must not reshuffle a bar
    somebody has already learned."""
    client, _ = stocked
    client.post('/ws/dispensers/save', json=[{'id': 1, 'led_color': '#123456'}])

    assert assign(client).get_json() == {'assigned': 1}
    given = colours()
    assert given[1] == '#123456'
    assert given[2] and given[2] != '#123456'


def test_a_new_pump_does_not_get_a_near_twin_of_an_old_one(stocked):
    client, _ = stocked
    assign(client)
    before = colours()

    third = Dispenser(db.session.get(Ingredient, 4))
    third.id = 3
    db.session.add(third)
    db.session.commit()

    assign(client)
    after = colours()
    assert after[1] == before[1] and after[2] == before[2]
    assert after[3] not in (before[1], before[2])


def test_doing_it_again_changes_nothing(stocked):
    client, _ = stocked
    assign(client)
    once = colours()
    assert assign(client).get_json() == {'assigned': 0}
    assert colours() == once


def test_the_whole_lot_can_be_redone_on_purpose(stocked):
    client, _ = stocked
    client.post('/ws/dispensers/save', json=[{'id': 1, 'led_color': '#123456'}])

    assert assign(client, replace=True).get_json() == {'assigned': 2}
    assert colours()[1] != '#123456'


def test_a_machine_with_no_pumps_is_not_an_error(tree, options, globals_stub, client):
    assert client.post('/ws/dispensers/leds/assign', json={}).get_json() == {'assigned': 0}


# --- uploading is not showing ----------------------------------------------
#
# The bug this covers: every colour went out, every packet was acknowledged,
# the count came back as the number of pumps, and not one light changed. A
# board keeps its animations in a table and the animation already playing
# holds the segments it was handed when it started, so rewriting the table
# changes nothing until something starts it again.

def test_uploading_a_colour_is_followed_by_the_command_that_starts_it(stocked):
    client, fake = stocked
    client.post('/ws/dispensers/save',
                json=[{'id': 1, 'led_color': '#111111'}, {'id': 2, 'led_color': '#222222'}])

    assert broadcasts(fake) == [driver_module.PACKET_LED_IDLE]

    # And after the uploads, not before, or it starts the old ones again.
    last_upload = max(i for i, (dest, *_) in enumerate(fake.sent)
                      if dest != driver_module.DEST_BROADCAST)
    idle = fake.sent.index((driver_module.DEST_BROADCAST,
                            driver_module.PACKET_LED_IDLE, 0, 0, 0, 0))
    assert idle > last_upload


def test_the_button_tells_pumps_that_are_believed_to_know_already(stocked):
    """The pumps can be power cycled without the server hearing about it.

    That is what the button is for, so a memory of what they were last told is
    exactly the wrong thing to consult.
    """
    client, fake = stocked
    client.post('/ws/dispensers/save',
                json=[{'id': 1, 'led_color': '#111111'}, {'id': 2, 'led_color': '#222222'}])
    fake.sent.clear()

    assert client.post('/ws/dispensers/leds').get_json() == {'lit': 2}
    assert told(fake) == {0, 1}


def test_nothing_is_said_twice_when_nobody_asked_for_it(stocked):
    """Every segment sent is taken from a pool of thirty-two the board never
    hands back, so the automatic relights have to stay quiet when nothing has
    changed."""
    from bartendro.view.ws.dispenser import show_dispenser_lights

    client, fake = stocked
    client.post('/ws/dispensers/save',
                json=[{'id': 1, 'led_color': '#111111'}, {'id': 2, 'led_color': '#222222'}])
    fake.sent.clear()

    show_dispenser_lights()
    assert told(fake) == set()


# --- a pump in trouble -----------------------------------------------------

def test_a_faulty_pump_flashes_instead_of_showing_its_colour(stocked):
    from bartendro import app

    client, fake = stocked
    client.post('/ws/dispensers/save', json=[{'id': 1, 'led_color': '#ff0000'}])
    fake.sent.clear()

    app.driver.mark_faulted(0, "stuck mid-dispense")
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


def test_a_pump_that_works_again_goes_back_to_its_colour(stocked):
    from bartendro import app

    client, fake = stocked
    client.post('/ws/dispensers/save', json=[{'id': 1, 'led_color': '#00b4b4'}])
    app.driver.mark_faulted(0, "stuck mid-dispense")
    client.post('/ws/dispensers/leds')
    fake.sent.clear()

    app.driver.clear_fault(0)
    client.post('/ws/dispensers/leds')
    segments = [(val0, val1, val2) for dest, type, val0, val1, val2, val3 in fake.sent
                if dest == 0 and type == driver_module.PACKET_PATTERN_ADD_SEGMENT]
    assert (0, 180, 180) in segments
    assert (255, 0, 0) not in segments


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


# --- closing the definition ------------------------------------------------
#
# A board part way through a definition refuses every later one until it is
# power cycled, so a lost finish does not cost one colour, it costs every
# colour that pump will be given for the rest of the evening. The robot's own
# log showed five pumps in a row losing exactly this packet and nothing else.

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


def test_giving_up_on_one_pump_does_not_stop_the_rest(stocked):
    client, fake = stocked
    client.post('/ws/dispensers/save',
                json=[{'id': 1, 'led_color': '#111111'}, {'id': 2, 'led_color': '#222222'}])
    fake.sent.clear()

    from bartendro import app

    def deaf_to_one(dest, type, val0, val1=0, val2=0, val3=0):
        fake.sent.append((dest, type, val0, val1, val2, val3))
        return not (dest == 0 and type == driver_module.PACKET_PATTERN_FINISH)

    app.driver._send_packet8 = deaf_to_one
    assert client.post('/ws/dispensers/leds').get_json() == {'lit': 1}
    assert 1 in told(fake), "the pump that was fine still got its colour"


def test_a_pump_put_back_to_stock_is_not_counted_as_lit(stocked):
    """The number goes to somebody who just pressed Set lights. Putting a pump
    back to what it came with is work done, but it is not a pump lit."""
    client, _fake = stocked
    client.post('/ws/dispensers/save', json=[{'id': 1, 'led_color': '#00b4b4'}])

    # Pump 1 has a colour, pump 2 has never been given one.
    assert client.post('/ws/dispensers/leds').get_json() == {'lit': 1}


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
