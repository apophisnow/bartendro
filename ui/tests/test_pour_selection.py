# -*- coding: utf-8 -*-
"""Which dispenser a pour actually reaches for.

Exercises the selection inside _state_pouring directly. Going through the
state machine would drag in the lock, the LEDs and the drink log, none of
which have an opinion about which pump gets picked.
"""
import pytest

from bartendro import app, db, mixer as mixer_module
from bartendro.mixer import LEVEL_OK, LEVEL_LOW, LEVEL_OUT, Mixer, Recipe
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient


class FakeDriver(object):
    def __init__(self, count):
        self._count = count
        self.directions = []

    def count(self):
        return self._count

    def led_dispense(self):
        pass

    def set_motor_direction(self, dispenser, direction):
        self.directions.append(dispenser)


@pytest.fixture
def pour(tree, monkeypatch):
    """Stock some dispensers, then report what one pour would send to which."""
    monkeypatch.setattr(app, 'options',
                        type('O', (), {'use_liquid_level_sensors': True})(), raising=False)

    def go(loadout, want, sensors=True):
        """loadout: [(ingredient_id, level_state)]; want: {ingredient_id: ml}."""
        app.options.use_liquid_level_sensors = sensors
        for number, (ingredient_id, level) in enumerate(loadout, start=1):
            dispenser = Dispenser(db.session.get(Ingredient, ingredient_id))
            dispenser.id = number
            dispenser.level_state = level
            db.session.add(dispenser)
        db.session.commit()

        bot = Mixer.__new__(Mixer)
        bot.driver = FakeDriver(len(loadout))
        bot.disp_count = len(loadout)
        bot.recipe = Recipe()
        bot.recipe.data = want

        sent = {}
        bot._dispense_recipe = lambda recipe, *a: sent.update(recipe)
        bot._state_pouring()
        # Keyed by dispenser index; report it one-based, as the machine is
        # labelled and as the error messages count.
        return {index + 1: ml for index, ml in sent.items()}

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


def test_the_test_button_runs_the_pump_that_was_pressed(tree, monkeypatch):
    """Not the first bottle of that thing, which is a different pump."""
    monkeypatch.setattr(app, 'options',
                        type('O', (), {'use_liquid_level_sensors': True})(), raising=False)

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
