# -*- coding: utf-8 -*-
"""Shutting the door on somebody guessing a PIN.

Four digits is ten thousand guesses, and a wristband left on the bar is an
unlimited number of attempts at whoever's band it is. The tag says who and the
PIN is the only part that proves it, so how fast guesses can be made is the
whole of the protection.

No clock here: the escalation is arithmetic and the waiting is the caller's,
so both can be read without either.
"""
from bartendro.pinlock import (ALLOWED, FIRST_WAIT, MAX_WAIT, Throttle,
                               wait_after)


# --- the escalation ----------------------------------------------------------

def test_a_fumble_costs_nothing():
    """Almost every wrong PIN is a mistype on a tablet keypad behind a bar."""
    for failures in range(ALLOWED + 1):
        assert wait_after(failures) == 0


def test_the_door_shuts_after_that():
    assert wait_after(ALLOWED + 1) == FIRST_WAIT


def test_and_the_wait_doubles():
    assert wait_after(ALLOWED + 2) == FIRST_WAIT * 2
    assert wait_after(ALLOWED + 3) == FIRST_WAIT * 4


def test_it_stops_growing_somewhere():
    """Long enough that guessing is hopeless, short enough that somebody
    locked out by a colleague's mistake is not stuck for the evening."""
    assert wait_after(ALLOWED + 40) == MAX_WAIT


def test_guessing_the_range_is_not_an_evening():
    """The number that matters. Ten thousand guesses at this rate is not
    something anybody finishes while the party is on."""
    seconds = sum(wait_after(n) for n in range(1, 10_000))
    assert seconds > 24 * 3600


# --- the door itself ---------------------------------------------------------

def test_nobody_is_waiting_to_begin_with():
    assert Throttle().blocked_for(1, now=0) == 0


def test_three_wrong_and_the_fourth_shuts_it():
    door = Throttle()
    for _ in range(ALLOWED):
        assert door.failed(1, now=0) == 0
    assert door.failed(1, now=0) == FIRST_WAIT
    assert door.blocked_for(1, now=0) == FIRST_WAIT


def test_the_wait_runs_down():
    door = Throttle()
    for _ in range(ALLOWED + 1):
        door.failed(1, now=0)

    assert door.blocked_for(1, now=FIRST_WAIT - 1) == 1
    assert door.blocked_for(1, now=FIRST_WAIT) == 0


def test_the_right_pin_forgets_the_wrong_ones():
    door = Throttle()
    for _ in range(ALLOWED + 1):
        door.failed(1, now=0)
    door.passed(1)

    assert door.blocked_for(1, now=0) == 0
    # And from a clean sheet: the next fumble is free again.
    assert door.failed(1, now=0) == 0


def test_one_person_locked_out_is_not_all_of_them():
    """Otherwise anybody could shut the whole bar out of its own machine by
    guessing at one account."""
    door = Throttle()
    for _ in range(ALLOWED + 1):
        door.failed(1, now=0)

    assert door.blocked_for(2, now=0) == 0
