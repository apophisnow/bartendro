# -*- coding: utf-8 -*-
"""Deciding which loaded product satisfies what a recipe asked for.

A recipe names an ingredient; the machine holds whatever bottles are plumbed
right now. Those are rarely the same thing. A recipe calling for Bourbon should
be made with the Eagle Rare that is actually loaded, without editing the recipe
or duplicating it per bar.

Resolution runs at request time for the same reason the machine/person split
does: it is a fact about this machine's current state, not about the recipe.
"""


def resolve(ingredient, dispensers):
    """The loaded ingredient that will be poured for `ingredient`, or None.

    `dispensers` maps ingredient_id -> Dispenser.

    An exact match always wins: asking for Eagle Rare when Eagle Rare is loaded
    pours Eagle Rare. Failing that, an abstract ingredient falls through to the
    most-preferred loaded member of any class it heads.

    The reverse is deliberately not done -- a recipe naming a specific product
    is a choice, and quietly pouring a generic in its place would undo it.
    """
    if ingredient is None:
        return None

    if ingredient.id in dispensers:
        return ingredient

    for child in _descendants(ingredient):
        if child.id in dispensers:
            return child

    return None


def _descendants(ingredient, seen=None):
    """Everything under `ingredient`, nearest and most-preferred first.

    Depth first, so a specific bottle is reached through its own category
    rather than by scanning every category at once: Eagle Rare sits under
    Bourbon under Whiskey, and asking for Whiskey should find it without
    anyone having listed it under Whiskey by hand.

    `seen` guards against a cycle. The editor refuses to create one, but a
    database edited by hand should not be able to hang the machine.
    """

    seen = seen if seen is not None else {ingredient.id}
    children = sorted(
        (c for c in getattr(ingredient, 'children', []) if c.can_substitute),
        key=lambda c: (c.substitute_rank or 0, c.name or ''),
    )

    for child in children:
        if child.id in seen:
            continue
        seen.add(child.id)
        yield child
        for deeper in _descendants(child, seen):
            yield deeper


def candidates(ingredient):
    """Every product that could satisfy `ingredient`, in preference order.

    Used to explain a substitution in the UI, and to show a bartender what an
    unavailable drink is waiting on.
    """
    out = [ingredient]
    for child in _descendants(ingredient):
        if child not in out:
            out.append(child)
    return out
