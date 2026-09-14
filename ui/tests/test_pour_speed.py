# -*- coding: utf-8 -*-
"""What turbo mode actually does.

It was a stored option nobody read: the Settings page offered "pour faster, at
some cost to accuracy" and the switch changed nothing at all, because speed
was picked from the volume alone.
"""
import pytest

from bartendro import app
from bartendro.mixer import FULL_SPEED, HALF_SPEED, SLOW_DISPENSE_THRESHOLD, Mixer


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
