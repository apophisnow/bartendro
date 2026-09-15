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

# Full chroma, and nothing else. At this saturation and lightness every colour
# comes out with one channel wide open and another right off, which is the most
# a three-colour LED behind a bottle can do -- anything mixed towards white or
# down towards grey arrives as the same pale wash from across a room.
#
# The cost is that hue is the only thing telling two pumps apart, so fifteen
# pumps are twenty-four degrees apart rather than being spread over lightness
# as well. Worth it: a washed-out colour nobody can name is not a label.
SATURATION = 1.0
LIGHTNESS = 0.5


def distinct_colours(count):
    """`count` colours as "#rrggbb", each as unlike its neighbours as possible."""
    if count <= 0:
        return []

    stride = _stride(count)
    out = []
    for position in range(count):
        hue = ((position * stride) % count) / float(count)
        red, green, blue = colorsys.hls_to_rgb(hue, LIGHTNESS, SATURATION)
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
