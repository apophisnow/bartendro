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

    for group in ingredient.heads_groups:
        for member in sorted(group.members, key=lambda m: (m.sequence, m.id)):
            if member.ingredient_id in dispensers:
                return member.ingredient

    return None


def candidates(ingredient):
    """Every product that could satisfy `ingredient`, in preference order.

    Used to explain a substitution in the UI, and to show a bartender what an
    unavailable drink is waiting on.
    """
    out = [ingredient]
    for group in ingredient.heads_groups:
        for member in sorted(group.members, key=lambda m: (m.sequence, m.id)):
            if member.ingredient not in out:
                out.append(member.ingredient)
    return out
