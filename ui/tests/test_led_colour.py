# -*- coding: utf-8 -*-
"""Giving each pump a colour of its own."""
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

    def _send_packet8(self, dest, type, val0, val1=0, val2=0, val3=0):
        self.sent.append((dest, type, val0, val1, val2, val3))
        return True


def make_driver():
    bot = driver_module.RouterDriver.__new__(driver_module.RouterDriver)
    fake = FakeDriver()
    bot.software_only = False
    bot._send_packet8 = fake._send_packet8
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
    assert {dest for dest, *_ in fake.sent} == {1}


def test_nonsense_is_refused_rather_than_stored(stocked):
    client, _ = stocked
    assert client.post('/ws/dispensers/save',
                       json=[{'id': 1, 'led_color': 'teal'}]).status_code == 400


def test_a_colour_can_be_cleared(stocked):
    client, fake = stocked
    client.post('/ws/dispensers/save', json=[{'id': 1, 'led_color': '#ffffff'}])
    fake.sent.clear()

    client.post('/ws/dispensers/save', json=[{'id': 1, 'led_color': ''}])
    db.session.expire_all()
    assert db.session.get(Dispenser, 1).led_color == ''
    assert fake.sent == [], "nothing to say to a pump with no colour"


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
    assert {dest for dest, *_ in fake.sent} == {0, 1}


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
    assert {dest for dest, *_ in fake.sent} == {0, 1}, "both pumps told"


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
