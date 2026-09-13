# -*- coding: utf-8 -*-
"""Ingredient amount units.

A recipe amount is a number plus a unit. Parts are relative and only mean
something against a total; the rest are absolute. They are otherwise the same
arithmetic -- 5:3:3:2 parts of a 120 ml drink is the same recipe as
50:30:30:20 ml -- so the unit records how the amount was written down, and
whether the pump can be asked to deliver it.
"""

UNIT_PARTS = 0
UNIT_ML = 1
UNIT_OZ = 2
UNIT_DASH = 3
UNIT_PIECE = 4

UNIT_NAMES = {
    UNIT_PARTS: "parts",
    UNIT_ML: "ml",
    UNIT_OZ: "oz",
    UNIT_DASH: "dash",
    UNIT_PIECE: "pcs",
}

ML_PER_OZ = 29.5735

# Nominal only. Definitions run from about three drops (0.15 ml) to the
# textbook 1/32 oz (0.92 ml); this is recorded so a recipe can be displayed
# and its ethanol counted, never so it can be dispensed.
ML_PER_DASH = 0.92

# One pump tick is 1 / TICKS_PER_ML = 0.36 ml, so even the most generous
# reading of a dash is under three ticks. Dashes and garnishes are always a
# person's job regardless of whether the bottle happens to be plumbed.
NON_DISPENSABLE_UNITS = frozenset([UNIT_DASH, UNIT_PIECE])

# Below this, a pumped amount stops being trustworthy. Used to warn in the
# recipe editor.
MIN_MEANINGFUL_ML = 2.0

# An ingredient the machine cannot pour only makes a drink unavailable if it
# carries real volume. Below this it falls through to an instruction instead,
# which is what keeps a garnish or a splash of bitters from greying out an
# otherwise perfectly pourable drink.
MIN_BLOCKING_ML = 5.0


def by_name(name, default=UNIT_PARTS):
    """The unit constant for a name as it travels over the wire.

    Callers receive units as strings from JSON but compare them as constants,
    so this is the one place that mapping lives.
    """

    if isinstance(name, int):
        return name
    return {v: k for k, v in UNIT_NAMES.items()}.get(name, default)


def is_dispensable(unit):
    """Can the hardware be asked to deliver this unit at all?"""
    return unit not in NON_DISPENSABLE_UNITS


def to_ml(value, unit):
    """Absolute volume for an amount, or None if the unit is relative.

    Parts have no absolute size on their own -- they need the drink's total
    volume, which is the caller's business.
    """
    if unit == UNIT_ML:
        return float(value)
    if unit == UNIT_OZ:
        return float(value) * ML_PER_OZ
    if unit == UNIT_DASH:
        return float(value) * ML_PER_DASH
    return None  # parts are relative; a piece has no volume


def format_amount(value, unit):
    """Human-readable amount, as it would read on a recipe card."""
    name = UNIT_NAMES.get(unit, "")
    number = ("%g" % float(value))
    if unit == UNIT_DASH:
        return "%s %s" % (number, "dash" if float(value) == 1 else "dashes")
    if unit == UNIT_PARTS:
        return "%s %s" % (number, "part" if float(value) == 1 else "parts")
    return "%s %s" % (number, name)
