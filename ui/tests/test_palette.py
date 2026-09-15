# -*- coding: utf-8 -*-
"""Colours far enough apart to tell one pump from another."""
import re

import pytest

from bartendro.palette import distinct_colours

HEX = re.compile(r"^#[0-9a-f]{6}$")


@pytest.mark.parametrize("count", [0, 1, 2, 3, 5, 12, 15, 24])
def test_every_pump_gets_its_own_colour(count):
    colours = distinct_colours(count)
    assert len(colours) == count
    assert len(set(colours)) == count, "two pumps the same is the one thing to avoid"
    assert all(HEX.match(c) for c in colours)


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def distance(a, b):
    return sum((x - y) ** 2 for x, y in zip(rgb(a), rgb(b))) ** 0.5


def test_neighbouring_pumps_do_not_look_alike():
    """Two pumps side by side in a dark cabinet are the ones that must differ."""
    colours = distinct_colours(15)
    for a, b in zip(colours, colours[1:]):
        assert distance(a, b) > 90, (a, b)


def test_nothing_comes_out_black_or_white():
    """A pump that looks off, or one that washes out, tells you nothing."""
    for colour in distinct_colours(15):
        red, green, blue = rgb(colour)
        assert 25 < (red + green + blue) / 3 < 235, colour


def test_the_same_machine_gets_the_same_colours_every_time():
    """So reassigning does not shuffle a bar somebody has learned."""
    assert distinct_colours(15) == distinct_colours(15)


@pytest.mark.parametrize("count", [1, 2, 3, 5, 12, 15, 24])
def test_every_colour_is_full_chroma(count):
    """One channel wide open and another right off, which is the most a
    three-colour LED behind a bottle can do. Anything mixed towards white or
    down towards grey arrives as the same pale wash from across a room."""
    for colour in distinct_colours(count):
        red, green, blue = rgb(colour)
        assert max(red, green, blue) == 255, colour
        assert min(red, green, blue) == 0, colour
