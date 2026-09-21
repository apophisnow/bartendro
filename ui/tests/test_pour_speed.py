# -*- coding: utf-8 -*-
"""What turbo mode actually does.

It was a stored option nobody read: the Settings page offered "pour faster, at
some cost to accuracy" and the switch changed nothing at all, because speed
was picked from the volume alone.
"""
import pytest

from bartendro import app
from bartendro.mixer import (FULL_SPEED, HALF_SPEED, SLOW_DISPENSE_THRESHOLD,
                             Mixer, Recipe)


@pytest.fixture
def bot(options):
    return Mixer.__new__(Mixer)


def test_normal_mode_creeps_the_whole_way(bot, options):
    options.turbo_mode = False
    assert bot._pour_speed(5) == HALF_SPEED
    assert bot._pour_speed(SLOW_DISPENSE_THRESHOLD) == HALF_SPEED
    assert bot._pour_speed(250) == HALF_SPEED


def test_turbo_opens_up_once_there_is_enough_liquid(bot, options):
    options.turbo_mode = True
    assert bot._pour_speed(SLOW_DISPENSE_THRESHOLD) == FULL_SPEED
    assert bot._pour_speed(250) == FULL_SPEED


def test_turbo_still_creeps_through_small_amounts(bot, options):
    """A fast pump overshoots, and on a dash that is most of the dash."""
    options.turbo_mode = True
    assert bot._pour_speed(SLOW_DISPENSE_THRESHOLD - 1) == HALF_SPEED
    assert bot._pour_speed(5) == HALF_SPEED


def test_the_switch_is_the_only_difference_for_a_large_pour(bot, options):
    options.turbo_mode = False
    slow = bot._pour_speed(100)
    options.turbo_mode = True
    assert bot._pour_speed(100) != slow


# --- one pour asking for it on its own ----------------------------------------
#
# The glass of water handed to somebody the bar has stopped serving. Nobody is
# measuring it, and they are standing there while it creeps out of the pump.

def test_a_pour_can_ask_for_full_speed_on_a_machine_that_creeps(bot, options):
    options.turbo_mode = False

    assert bot._pour_speed(250) == HALF_SPEED
    assert bot._pour_speed(250, fast=True) == FULL_SPEED


def test_asking_for_it_still_creeps_through_a_small_amount(bot, options):
    """That rule is about overshoot, not about haste."""
    options.turbo_mode = False

    assert bot._pour_speed(SLOW_DISPENSE_THRESHOLD - 1, fast=True) == HALF_SPEED


def test_not_asking_leaves_every_other_pour_where_it_was(bot, options):
    options.turbo_mode = False
    assert bot._pour_speed(250, fast=False) == HALF_SPEED
    options.turbo_mode = True
    assert bot._pour_speed(250, fast=False) == FULL_SPEED


def test_the_pour_in_hand_is_what_decides(bot, options):
    """The other half of the link: the flag reaches the pump from the recipe
    being poured, not from the argument it arrived in."""
    options.turbo_mode = False

    bot.recipe = Recipe()
    bot.recipe.fast = True
    assert bot._speed_for(250) == FULL_SPEED

    bot.recipe.fast = False
    assert bot._speed_for(250) == HALF_SPEED


def test_the_request_carries_it_to_the_mixer(client, options, globals_stub, monkeypatch):
    """End to end, because the flag is worth nothing if it stops at the door."""
    from types import SimpleNamespace
    from bartendro import db
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.ingredient import Ingredient

    options.use_liquid_level_sensors = False
    options.must_login_to_dispense = False
    options.bac_cutoff = 0

    water = Ingredient(name='Water', desc='')
    water.id = 90
    water.abv = 0
    db.session.add(water)
    dispenser = Dispenser(water)
    dispenser.id = 1
    dispenser.level_state = 1
    db.session.add(dispenser)
    db.session.commit()

    asked = {}
    monkeypatch.setattr(
        app, 'mixer',
        SimpleNamespace(
            make_drink=lambda drink, recipe, fast=False: asked.update(fast=fast) or {},
            check_levels=lambda: None),
        raising=False)

    client.post('/ws/drink/0/pour',
                json={'volumes': {'90': 150}, 'batch': True, 'fast': True})
    assert asked == {'fast': True}

    client.post('/ws/drink/0/pour', json={'volumes': {'90': 150}, 'batch': True})
    assert asked == {'fast': False}
