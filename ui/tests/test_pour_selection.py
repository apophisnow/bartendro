# -*- coding: utf-8 -*-
"""Which dispenser a pour actually reaches for.

Exercises the selection inside _state_pouring directly. Going through the
state machine would drag in the lock, the LEDs and the drink log, none of
which have an opinion about which pump gets picked.
"""
import pytest

from conftest import FakeDriver

from bartendro import db, mixer as mixer_module
from bartendro.mixer import LEVEL_OK, LEVEL_LOW, LEVEL_OUT, Mixer, Recipe
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient


@pytest.fixture
def pour(tree, options):
    """Stock some dispensers, then report what one pour would send to which."""

    def go(loadout, want, sensors=True, missing=(), ids=None):
        """loadout: [(ingredient_id, level_state)]; want: {ingredient_id: ml}.

        `missing` names zero-based positions whose pump is unplugged. `ids`
        gives the rows numbers of their own, for the one thing that cares
        whether a dispenser is named by its row or by its place in the chain.
        """
        options.use_liquid_level_sensors = sensors
        numbers = ids or range(1, len(loadout) + 1)
        for number, (ingredient_id, level) in zip(numbers, loadout):
            dispenser = Dispenser(db.session.get(Ingredient, ingredient_id))
            dispenser.id = number
            dispenser.level_state = level
            db.session.add(dispenser)
        db.session.commit()

        bot = Mixer.__new__(Mixer)
        bot.driver = FakeDriver(len(loadout), missing)
        bot.disp_count = len(loadout)
        bot.recipe = Recipe()
        bot.recipe.data = want

        sent = {}
        bot._dispense_recipe = lambda recipe, *a: sent.update(recipe)
        bot._state_pouring()
        # What the mixer will hand back to the pour log. Left on the fixture
        # rather than returned, so the assertions above keep reading as one
        # thing -- which pump ran -- and the ones below read as another: what
        # was written down about it.
        go.served_by = dict(bot.recipe.served_by)
        # Keyed by dispenser index; report it one-based, as the machine is
        # labelled and as the error messages count.
        return {index + 1: ml for index, ml in sent.items()}

    go.served_by = {}
    return go


def test_one_bottle_pours_from_its_dispenser(pour):
    assert pour([(3, LEVEL_OK), (11, LEVEL_OK)], {3: 44}) == {1: 44}


def test_two_of_the_same_bottle_pour_once_between_them(pour):
    # Not once each: the recipe asked for 44 ml, and 44 ml is what leaves the
    # machine however many bottles of it are plumbed in.
    assert pour([(11, LEVEL_OK), (11, LEVEL_OK)], {11: 44}) == {1: 44}


def test_an_empty_bottle_hands_over_to_its_spare(pour):
    assert pour([(11, LEVEL_OUT), (11, LEVEL_OK)], {11: 44}) == {2: 44}


def test_the_low_bottle_is_drained_before_the_full_one(pour):
    # So that one runs out completely and can be swapped, rather than both
    # sitting half full.
    assert pour([(11, LEVEL_OK), (11, LEVEL_LOW)], {11: 44}) == {2: 44}


def test_and_keeps_being_drained_once_it_is_low(pour):
    assert pour([(11, LEVEL_LOW), (11, LEVEL_OK)], {11: 44}) == {1: 44}


def test_every_bottle_empty_refuses_the_drink(pour):
    with pytest.raises(mixer_module.BartendroCantPourError):
        pour([(11, LEVEL_OUT), (11, LEVEL_OUT)], {11: 44})


def test_without_sensors_the_first_dispenser_wins(pour):
    assert pour([(11, LEVEL_OUT), (11, LEVEL_OK)], {11: 44}, sensors=False) == {1: 44}


def test_an_ingredient_nobody_holds_refuses_the_drink(pour):
    with pytest.raises(mixer_module.BartendroCantPourError):
        pour([(11, LEVEL_OK)], {3: 44})


def test_the_test_button_runs_the_pump_that_was_pressed(tree, options):
    """Not the first bottle of that thing, which is a different pump."""
    for number in (1, 2):
        dispenser = Dispenser(db.session.get(Ingredient, 11))
        dispenser.id = number
        dispenser.level_state = LEVEL_OK
        db.session.add(dispenser)
    db.session.commit()

    bot = Mixer.__new__(Mixer)
    bot.driver = FakeDriver(2)
    bot.disp_count = 2
    bot.recipe = Recipe()
    bot.recipe.data = {11: 20}
    bot.recipe.dispenser = db.session.get(Dispenser, 2)

    sent = {}
    bot._dispense_recipe = lambda recipe, *a: sent.update(recipe)
    bot._state_test_dispense()

    assert sent == {1: 20}, "dispenser 2 is index 1"


# --- a gap in the chain ----------------------------------------------------
#
# One unplugged pump used to slide every dispenser after it down a place: the
# driver recorded dispensers in the order they answered, while everything else
# numbers them by their position in the chain. Asking for the fourth bottle
# ran the fifth pump, which is the worst kind of wrong -- it pours, and it
# pours the wrong thing.

def test_a_gap_does_not_renumber_the_dispensers_after_it(pour):
    assert pour([(3, LEVEL_OK), (11, LEVEL_OK), (13, LEVEL_OK), (10, LEVEL_OK)],
                {13: 44}, missing=[1]) == {3: 44}


def test_a_bottle_on_an_unplugged_pump_cannot_be_poured(pour):
    with pytest.raises(mixer_module.BartendroCantPourError):
        pour([(3, LEVEL_OK), (11, LEVEL_OK)], {11: 44}, missing=[1])


def test_a_spare_is_used_when_the_first_bottle_s_pump_is_unplugged(pour):
    assert pour([(3, LEVEL_OK), (3, LEVEL_OK)], {3: 44}, missing=[0]) == {2: 44}


# --- and what the mixer says about it afterwards ------------------------------
#
# The pour log has to record which pump served each ingredient, and this is the
# only moment anybody knows: the choice below was made from levels read a
# moment earlier, inside the lock, and is gone by the time the log is written.
# Anything reconstructing it later would answer "the first bottle of that
# thing", which is exactly the answer these tests show to be wrong.

def test_the_pump_that_poured_is_the_one_reported(pour):
    pour([(11, LEVEL_OK), (11, LEVEL_OK)], {11: 44})
    assert pour.served_by == {11: 1}


def test_a_spare_taking_over_is_reported_as_the_spare(pour):
    """The case a later reconstruction gets wrong: it would say dispenser 1."""
    pour([(11, LEVEL_OUT), (11, LEVEL_OK)], {11: 44})
    assert pour.served_by == {11: 2}


def test_the_low_bottle_being_drained_first_is_reported_too(pour):
    pour([(11, LEVEL_OK), (11, LEVEL_LOW)], {11: 44})
    assert pour.served_by == {11: 2}


def test_every_ingredient_of_a_mixed_drink_gets_one(pour):
    pour([(3, LEVEL_OK), (11, LEVEL_OK)], {3: 44, 11: 20})
    assert pour.served_by == {3: 1, 11: 2}


def test_a_line_that_came_to_nothing_reports_no_pump(pour):
    """Nothing left the bottle, so nothing is claimed to have."""
    assert pour([(3, LEVEL_OK), (11, LEVEL_OK)], {3: 44, 11: 0}) == {1: 44}
    assert pour.served_by == {3: 1}


def test_the_pump_is_named_by_its_row_and_not_its_place_in_the_chain(pour):
    """The two agree on every ordinary machine, and the row is what is meant.

    A refill and a container both point at the row, so a log that recorded the
    position would silently describe a different pump the moment the numbers
    stopped lining up.
    """
    pour([(3, LEVEL_OK), (11, LEVEL_OK)], {11: 44}, ids=[5, 9])
    assert pour.served_by == {11: 9}
