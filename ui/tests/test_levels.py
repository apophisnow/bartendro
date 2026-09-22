# -*- coding: utf-8 -*-
"""Knowing a bottle is empty without a sensor to read it.

`use_liquid_level_sensors` is off by default, so on a stock machine nothing has
ever been able to say whether there is liquid in a bottle. `level_state` held
whatever the last sweep left behind, whenever the sensors were last switched
on, and everything that read it knew to distrust it.

A container closes that by arithmetic instead: it knows what it holds, a refill
says it is full, and a pour now records which pump served it. What is tested
here is that the arithmetic drives the same decisions a sensor would -- which
pump is chosen, what is on the menu, what the pump's light shows -- and that a
machine which tags nothing notices none of it.
"""
import pytest

from conftest import FakeDriver

from bartendro import app, db, levels
from bartendro.levels import LEVEL_OK, LEVEL_LOW, LEVEL_OUT
from bartendro.model.vessel import Vessel
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient

EAGLE_RARE = 3
TITOS = 11


@pytest.fixture
def bar(tree, options):
    """Three stocked pumps, no sensors, and nothing tagged yet."""
    options.use_liquid_level_sensors = False
    options.nfc_enabled = True
    options.nfc_glasses = True
    options.test_dispense_ml = 20

    for number, ingredient_id in ((1, EAGLE_RARE), (2, TITOS), (3, TITOS)):
        pump = Dispenser(db.session.get(Ingredient, ingredient_id))
        pump.id = number
        pump.level_state = LEVEL_OK
        db.session.add(pump)
    db.session.commit()
    return tree


def stand(pump_id, capacity, left=None, uid=None):
    """Put a measured vessel on a pump, holding what that pump holds."""
    dispenser = db.session.get(Dispenser, pump_id)
    vessel = Vessel(uid or 'TAG%d' % pump_id, '',
                    ingredient_id=dispenser.ingredient_id,
                    capacity_ml=capacity, created_at=0)
    db.session.add(vessel)
    db.session.flush()
    vessel.remaining_ml = capacity if left is None else left
    dispenser.vessel_id = vessel.id
    db.session.commit()
    return vessel


def left_in(vessel):
    db.session.expire_all()
    return db.session.get(Vessel, vessel.id).remaining_ml


def state(pump_id):
    db.session.expire_all()
    return db.session.get(Dispenser, pump_id).level_state


# --- the arithmetic -----------------------------------------------------------

def test_a_pour_comes_off_the_vessel_that_served_it(bar):
    vessel = stand(1, 750)
    levels.drew({1: 44})
    assert left_in(vessel) == 706


def test_each_pump_is_counted_against_its_own_vessel(bar):
    one = stand(1, 750)
    two = stand(2, 1000)
    levels.drew({1: 44, 2: 100})
    assert (left_in(one), left_in(two)) == (706, 900)


def test_a_pump_with_no_vessel_counts_nothing_and_does_not_mind(bar):
    levels.drew({1: 44})
    assert state(1) == LEVEL_OK


def test_a_vessel_nobody_has_measured_is_left_alone(bar):
    """There is nothing to count down from, and a guess would be worse."""
    vessel = stand(1, 0)
    levels.drew({1: 44})
    assert left_in(vessel) == 0
    assert state(1) == LEVEL_OK


def test_it_never_goes_below_empty(bar):
    """A vessel somebody topped up without saying so reads empty, not minus."""
    vessel = stand(1, 750, left=20)
    levels.drew({1: 200})
    assert left_in(vessel) == 0


# --- what the count means -----------------------------------------------------

def test_a_full_vessel_reads_ok(bar):
    stand(1, 750)
    levels.drew({1: 44})
    assert state(1) == LEVEL_OK


def test_it_reads_low_once_it_is_down_to_a_fraction(bar):
    stand(1, 1000, left=200)
    levels.drew({1: 60})            # 140 left, under a tenth and a half
    assert state(1) == LEVEL_LOW


def test_a_big_jug_gets_more_warning_than_a_small_bottle(bar):
    """Low is a fraction, because "fetch another" needs proportional notice.

    Both of these have 250 ml left. In the jug that is nearly gone; in the
    bottle it is half.
    """
    stand(1, 2000, left=250)
    stand(2, 500, left=250)
    assert (levels.state_of(db.session.get(Dispenser, 1)),
            levels.state_of(db.session.get(Dispenser, 2))) == (LEVEL_LOW, LEVEL_OK)


def test_it_reads_out_before_it_is_actually_empty(bar):
    """A pump draws air from the dregs, so out is near zero rather than zero."""
    stand(1, 750, left=60)
    levels.drew({1: 40})            # 20 left, under OUT_ML
    assert state(1) == LEVEL_OUT
    assert left_in(db.session.get(Vessel,
                                  db.session.get(Dispenser, 1).vessel_id)) == 20


def test_a_small_bottle_can_be_given_a_warning_of_its_own(bar):
    """The case the house rule cannot serve.

    A fifth of a 200 ml bottle is 40 ml, under the dregs figure -- so by the
    house rule it goes straight from full to empty. Saying where this
    particular vessel is low and where it is empty is what fixes it.
    """
    vessel = stand(1, 200, left=60)
    assert levels.state_of(db.session.get(Dispenser, 1)) == LEVEL_OK

    vessel.low_ml = 70
    vessel.out_ml = 15
    db.session.commit()
    assert levels.state_of(db.session.get(Dispenser, 1)) == LEVEL_LOW

    vessel.remaining_ml = 15
    db.session.commit()
    assert levels.state_of(db.session.get(Dispenser, 1)) == LEVEL_OUT


def test_zero_on_either_goes_back_to_the_house_rule(bar):
    vessel = stand(1, 1000, left=100)
    vessel.low_ml = 500
    db.session.commit()
    assert levels.state_of(db.session.get(Dispenser, 1)) == LEVEL_LOW

    vessel.low_ml = 0
    vessel.remaining_ml = 200          # a fifth, above the house fraction
    db.session.commit()
    assert levels.state_of(db.session.get(Dispenser, 1)) == LEVEL_OK


def test_the_two_set_the_wrong_way_round_read_as_empty(bar):
    """The safe direction to be wrong in: a bottle fetched early beats a pump
    sucking air."""
    vessel = stand(1, 1000, left=100)
    vessel.low_ml = 50
    vessel.out_ml = 500
    db.session.commit()
    assert levels.state_of(db.session.get(Dispenser, 1)) == LEVEL_OUT


def test_a_vessel_says_which_figures_are_actually_in_force(bar):
    """A blank box on the screen has to be able to say what blank means.

    The alternative was the fraction and the dregs figure copied into the
    browser and worked out a second time, which is one rule in two places --
    and the screen would go on showing the old answer after either changed.
    """
    vessel = stand(1, 1000)
    [shown] = [v for v in bar.get('/ws/containers').get_json()['containers']
               if v['id'] == vessel.id]
    assert (shown['low_ml'], shown['out_ml']) == (0, 0), "nobody has said"
    assert shown['low_at_ml'] == 1000 * levels.LOW_FRACTION
    assert shown['out_at_ml'] == levels.OUT_ML

    bar.post('/ws/containers/%d' % vessel.id, json={'low_ml': 400, 'out_ml': 20})
    [shown] = [v for v in bar.get('/ws/containers').get_json()['containers']
               if v['id'] == vessel.id]
    assert (shown['low_at_ml'], shown['out_at_ml']) == (400, 20)


def test_the_figures_in_force_are_about_this_vessel_and_not_the_glass_rule(bar):
    """A container on a pump is drawn from, not poured into.

    So the headroom a drinking glass gets -- see pour_ceiling -- has nothing to
    do with it, and its whole stated size is what the warnings are worked out
    against. With the option off, which is the default, a glass of this size
    would be held to 900.
    """
    app.options.exact_glass_sizes = False
    vessel = stand(1, 1000)
    [shown] = [v for v in bar.get('/ws/containers').get_json()['containers']
               if v['id'] == vessel.id]

    assert shown['capacity_ml'] == 1000
    assert shown['low_at_ml'] == 1000 * levels.LOW_FRACTION, \
        "worked out against the whole bottle"


def test_the_thresholds_survive_the_round_trip(bar):
    vessel = stand(1, 200)
    res = bar.post('/ws/containers/%d' % vessel.id,
                   json={'low_ml': 70, 'out_ml': 15})
    assert res.status_code == 200
    assert (res.get_json()['low_ml'], res.get_json()['out_ml']) == (70, 15)

    back = bar.post('/ws/containers/%d' % vessel.id, json={'low_ml': 0})
    assert back.get_json()['low_ml'] == 0, "0 is how an opinion is withdrawn"


def test_out_is_under_a_standard_pour(bar):
    """Or a bottle would be called full right up to refusing to serve one."""
    assert levels.OUT_ML < 44


# --- who gets to say ----------------------------------------------------------

def test_with_the_sensors_on_the_sweep_keeps_the_last_word(bar, options):
    """Ground truth beats arithmetic: it reads the bottle rather than reasoning.

    Asserted through `state_of`, which is what every reader asks, rather than
    off the column -- the column would answer OK here whatever the precedence
    rule said, so reading it would prove nothing.
    """
    options.use_liquid_level_sensors = True
    vessel = stand(1, 750, left=40)
    db.session.get(Dispenser, 1).level_state = LEVEL_OK
    db.session.commit()

    levels.drew({1: 30})
    assert left_in(vessel) == 10, "the count still runs, for the bottles page"
    assert levels.state_of(db.session.get(Dispenser, 1)) == LEVEL_OK, \
        "but it does not argue with a reading"


def test_with_the_sensors_on_an_empty_reading_is_believed_over_a_full_count(
        bar, options):
    """The other direction, so the rule is pinned from both sides."""
    options.use_liquid_level_sensors = True
    stand(1, 750)                       # the count says full
    db.session.get(Dispenser, 1).level_state = LEVEL_OUT
    db.session.commit()

    assert levels.state_of(db.session.get(Dispenser, 1)) == LEVEL_OUT


def test_with_them_off_the_count_is_what_decides(bar):
    stand(1, 750, left=40)
    levels.drew({1: 30})
    assert state(1) == LEVEL_OUT


def test_a_machine_that_tags_nothing_is_told_nothing(bar):
    """The fallback the whole feature rests on. A stale reading from whenever
    the sensors were last on must not start meaning something."""
    db.session.get(Dispenser, 1).level_state = LEVEL_OUT
    db.session.commit()

    assert levels.trusted(db.session.get(Dispenser, 1)) is False
    assert levels.state_of(db.session.get(Dispenser, 1)) == LEVEL_OK


def test_a_measured_vessel_is_trusted_without_any_sensor(bar):
    stand(1, 750)
    assert levels.trusted(db.session.get(Dispenser, 1)) is True


# --- and what follows from it -------------------------------------------------

def choose(bar, ingredient_id):
    """Which pump the mixer would reach for. Index, reported one-based."""
    from bartendro.mixer import Mixer

    bot = Mixer.__new__(Mixer)
    bot.driver = FakeDriver(3)
    bot.disp_count = 3
    rows = db.session.query(Dispenser).order_by(Dispenser.id).all()
    return bot._choose_dispenser(rows, ingredient_id) + 1


def test_an_emptied_vessel_hands_over_to_its_spare_with_no_sensors(bar):
    """The payoff. Before this, a machine with the sensors off chose the first
    bottle of a thing and went on choosing it after it had run dry."""
    stand(2, 750, left=10)
    stand(3, 750)
    assert choose(bar, TITOS) == 3


def test_the_low_one_is_drained_first_by_the_count_too(bar):
    stand(2, 1000)
    stand(3, 1000, left=100)
    assert choose(bar, TITOS) == 3


def test_an_untagged_machine_still_reaches_for_the_first_bottle(bar):
    assert choose(bar, TITOS) == 2


def test_every_bottle_counted_out_refuses_the_drink(bar):
    from bartendro.error import BartendroCantPourError

    stand(2, 750, left=5)
    stand(3, 750, left=5)
    with pytest.raises(BartendroCantPourError):
        choose(bar, TITOS)


def test_a_counted_out_bottle_leaves_the_menu(bar):
    """`_pourable` is what the drinks list and the recipe editor both read."""
    from bartendro.view.ws.drink import _pourable

    stand(1, 750, left=5)
    assert _pourable(db.session.get(Dispenser, 1)) is False
    assert _pourable(db.session.get(Dispenser, 2)) is True, "untagged, so fine"


def test_a_counted_out_bottle_flashes_its_pump(bar):
    """The error colour used to be reachable only with the sensors on."""
    from bartendro.router import driver
    from bartendro.view.ws.dispenser import wanted_light

    stand(1, 750, left=5)
    assert wanted_light(db.session.get(Dispenser, 1), 0) == driver.ERROR


# --- what counts, and what deliberately does not ------------------------------

def test_a_refill_puts_the_count_back(bar):
    vessel = stand(1, 750, left=5)
    levels.drew({1: 1})
    assert state(1) == LEVEL_OUT

    res = bar.post('/ws/containers/%d/refill' % vessel.id)
    assert res.status_code == 200
    assert left_in(vessel) == 750
    assert state(1) == LEVEL_OK


def test_a_pour_writes_it_through_from_the_log(bar):
    """The wiring, rather than the arithmetic: what _record_pour does with the
    mixer's answer about which pump served what."""
    from bartendro.view.ws.drink import _record_pour

    vessel = stand(1, 750)
    with app.test_request_context():
        _record_pour(None, {EAGLE_RARE: 44}, 44, {EAGLE_RARE: 1}, when=1)
    assert left_in(vessel) == 706


def test_a_pour_the_mixer_attributed_to_no_pump_counts_nothing(bar):
    """A garnish. There is no vessel it came out of."""
    from bartendro.view.ws.drink import _record_pour

    vessel = stand(1, 750)
    with app.test_request_context():
        _record_pour(None, {EAGLE_RARE: 44}, 44, {}, when=1)
    assert left_in(vessel) == 750


def test_a_test_dispense_counts_because_it_knows_its_millilitres(bar,
                                                                 monkeypatch,
                                                                 globals_stub):
    from types import SimpleNamespace

    vessel = stand(1, 750)
    monkeypatch.setattr(app, 'mixer', SimpleNamespace(
        dispense_ml=lambda dispenser, ml: {EAGLE_RARE: dispenser.id}),
        raising=False)

    res = bar.post('/ws/dispenser/1/test')
    assert res.status_code == 200, res.get_data(as_text=True)
    assert left_in(vessel) == 730


def test_a_pump_run_by_hand_does_not(bar):
    """It moves liquid and nobody knows how much -- and it is a line operation
    done while stocking, which ends in a refill that resets the count anyway.
    A count quietly slightly high beats one carrying an invented number."""
    vessel = stand(1, 750)

    bar.post('/ws/dispenser/1/on')
    bar.post('/ws/dispenser/1/off')

    assert left_in(vessel) == 750


def test_nor_does_cleaning(bar, monkeypatch, globals_stub):
    """Water through a line whose bottle may not even be attached."""
    from types import SimpleNamespace

    vessel = stand(1, 750)
    monkeypatch.setattr(app, 'mixer',
                        SimpleNamespace(clean=lambda: None), raising=False)

    assert bar.post('/ws/clean').status_code == 200
    assert left_in(vessel) == 750
