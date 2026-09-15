# -*- coding: utf-8 -*-
"""The blood-alcohol guess.

Pure arithmetic, so none of this needs a database or an app. What is being
pinned down is that the number lands where every published chart puts it, that
the elimination is applied to the body rather than to each drink, and that
somebody who declined to say how much they weigh still gets an answer -- with
the assumption reported rather than hidden.
"""

import pytest

from bartendro import bac

HOUR = 3600


def one_drink(when=0):
    """A US standard drink, as grams of ethanol at a moment."""
    return (when, bac.STD_DRINK_G)


def test_one_drink_for_an_average_man_matches_the_published_charts():
    # Every chart on every coaster puts a 140 lb man at about 0.03 after one.
    out = bac.estimate([one_drink(0)], weight_lb=140, sex='male', now=0)
    assert out['bac'] == pytest.approx(0.032, abs=0.002)


def test_the_same_drink_hits_a_smaller_person_harder():
    light = bac.estimate([one_drink(0)], weight_lb=110, sex='male', now=0)
    heavy = bac.estimate([one_drink(0)], weight_lb=220, sex='male', now=0)
    assert light['bac'] > heavy['bac']
    # Half the body, twice the concentration -- the formula is linear in mass.
    assert heavy['bac'] == pytest.approx(light['bac'] / 2, rel=0.01)


def test_sex_changes_the_answer_because_r_does():
    woman = bac.estimate([one_drink(0)], weight_lb=140, sex='female', now=0)
    man = bac.estimate([one_drink(0)], weight_lb=140, sex='male', now=0)
    assert woman['bac'] > man['bac']
    assert woman['bac'] / man['bac'] == pytest.approx(
        bac.R_MALE / bac.R_FEMALE, rel=0.01)


def test_ethanol_comes_from_volume_and_strength():
    # 44 ml of 40% spirit is 17.6 ml of ethanol, near enough 13.9 g.
    assert bac.ethanol_g(44, 40) == pytest.approx(13.88, abs=0.01)
    assert bac.ethanol_g(150, 0) == 0
    assert bac.ethanol_g(0, 40) == 0


# --- burning off ------------------------------------------------------------

def test_it_burns_off_over_time():
    drunk = bac.estimate([one_drink(0)], weight_lb=140, sex='male', now=0)
    later = bac.estimate([one_drink(0)], weight_lb=140, sex='male', now=HOUR)
    assert later['bac'] == pytest.approx(drunk['bac'] - bac.BURN_PER_HOUR,
                                         abs=0.0001)


def test_it_never_goes_below_zero():
    out = bac.estimate([one_drink(0)], weight_lb=140, sex='male',
                       now=10 * HOUR)
    assert out['bac'] == 0
    assert out['sober_in_hours'] == 0


def test_elimination_is_applied_to_the_body_not_to_each_drink():
    """Ten drinks over five hours is not ten separately expired drinks.

    This is the difference between a model that subtracts the burn from a
    running total and one that subtracts it from every drink on its own. The
    second reads almost sober here, because each drink has individually "run
    out" -- which is not how a liver works, and would let somebody who had
    been drinking steadily all evening see a number near zero.
    """
    steady = [one_drink(h * HOUR) for h in range(10)]
    out = bac.estimate(steady, weight_lb=180, sex='male', now=9 * HOUR)

    # Ten drinks in a 180 lb man is about 0.20 before any burn; nine hours
    # takes 0.135 off it.
    peak = bac.estimate(steady, weight_lb=180, sex='male', now=0)['bac']
    assert out['bac'] == pytest.approx(peak - 9 * bac.BURN_PER_HOUR,
                                       abs=0.0005)
    assert out['bac'] > 0.05


def test_a_long_gap_does_not_bank_credit():
    """An evening that stopped and restarted starts the second half sober.

    Without the floor inside the loop, the six hours of nothing would carry a
    negative balance forward and read stone cold sober through the second
    round.
    """
    out = bac.estimate([one_drink(0), one_drink(8 * HOUR)],
                       weight_lb=140, sex='male', now=8 * HOUR)
    alone = bac.estimate([one_drink(8 * HOUR)],
                         weight_lb=140, sex='male', now=8 * HOUR)
    assert out['bac'] == pytest.approx(alone['bac'], abs=0.0001)


def test_drinks_may_arrive_in_any_order():
    forwards = bac.estimate([one_drink(0), one_drink(2 * HOUR)],
                            weight_lb=140, sex='male', now=3 * HOUR)
    backwards = bac.estimate([one_drink(2 * HOUR), one_drink(0)],
                             weight_lb=140, sex='male', now=3 * HOUR)
    assert forwards == backwards


def test_yesterday_is_not_counted():
    out = bac.estimate([one_drink(-2 * 24 * HOUR)], weight_lb=140,
                       sex='male', now=0)
    assert out['bac'] == 0
    assert out['drinks'] == 0


# --- what somebody did not tell us ------------------------------------------

def test_an_unstated_build_is_assumed_and_said_so():
    out = bac.estimate([one_drink(0)], now=0)
    assert out['assumed_weight'] is True
    assert out['assumed_sex'] is True
    assert out['weight_lb'] == bac.DEFAULT_WEIGHT_LB
    assert out['sex'] == bac.DEFAULT_SEX
    # And the number is the one the default build would get.
    stated = bac.estimate([one_drink(0)], weight_lb=bac.DEFAULT_WEIGHT_LB,
                          sex=bac.DEFAULT_SEX, now=0)
    assert out['bac'] == stated['bac']


def test_half_a_build_is_half_an_assumption():
    out = bac.estimate([one_drink(0)], weight_lb=200, now=0)
    assert out['assumed_weight'] is False
    assert out['assumed_sex'] is True
    assert out['weight_lb'] == 200


def test_a_nonsense_sex_falls_back_rather_than_raising():
    out = bac.estimate([one_drink(0)], weight_lb=140, sex='wombat', now=0)
    assert out['assumed_sex'] is True
    assert out['sex'] == bac.DEFAULT_SEX


def test_nothing_drunk_is_zero_not_an_error():
    out = bac.estimate([], weight_lb=140, sex='male', now=1000)
    assert out['bac'] == 0
    assert out['drinks'] == 0
    assert out['ethanol_g'] == 0


def test_soft_drinks_do_not_count():
    out = bac.estimate([(0, 0.0)], weight_lb=140, sex='male', now=0)
    assert out['bac'] == 0
    assert out['drinks'] == 0


# --- what the screen reports ------------------------------------------------

def test_standard_drinks_are_counted_whatever_the_glass_was():
    out = bac.estimate([one_drink(0)] * 3, weight_lb=140, sex='male', now=0)
    assert out['drinks'] == pytest.approx(3, abs=0.01)
    assert out['ethanol_g'] == pytest.approx(3 * bac.STD_DRINK_G, abs=0.01)


def test_time_to_sober_is_the_same_model_run_forwards():
    out = bac.estimate([one_drink(0)] * 3, weight_lb=140, sex='male', now=0)
    assert out['sober_in_hours'] == pytest.approx(
        out['bac'] / bac.BURN_PER_HOUR, rel=0.01)
