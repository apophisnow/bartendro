# -*- coding: utf-8 -*-
"""Colours for the pumps, far enough apart to tell one from another.

Fifteen swatches picked by hand end up as fifteen shades of blue. Spacing them
round the colour wheel does better, but only if neighbouring pumps get
neighbouring numbers rather than neighbouring hues -- two pumps side by side in
a dark cabinet want to look nothing like each other, and the ones at opposite
ends of the machine can be similar without anyone minding.
"""
import colorsys
from math import gcd

# Where the colours sit: strong enough to read across a room, not so dark that
# a cheap LED renders them all as the same muddy glow.
SATURATION = 0.78
LIGHTNESS = 0.52
# How far the lightness moves between consecutive pumps, so more than a dozen
# can still be told apart once hue alone stops being enough.
LIGHTNESS_SWING = 0.13


def distinct_colours(count):
    """`count` colours as "#rrggbb", each as unlike its neighbours as possible."""
    if count <= 0:
        return []

    stride = _stride(count)
    out = []
    for position in range(count):
        hue = ((position * stride) % count) / float(count)
        lightness = LIGHTNESS + LIGHTNESS_SWING * ((position % 3) - 1)
        red, green, blue = colorsys.hls_to_rgb(hue, lightness, SATURATION)
        out.append("#%02x%02x%02x" % (round(red * 255), round(green * 255), round(blue * 255)))
    return out


def _stride(count):
    """A step round the wheel that visits every hue without repeating.

    Coprime with the count, or the sequence would loop early and hand the same
    colour to two pumps. Near two fifths of the way round to begin with, so
    consecutive pumps land well apart.
    """
    stride = max(1, round(count * 0.382))
    while gcd(stride, count) != 1:
        stride += 1
    return stride
