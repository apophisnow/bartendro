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

    `dispensers` maps ingredient_id -> Dispenser, and holds only what can
    actually pour: a bottle the sensors call empty is not in it. That is what
    lets a recipe asking for Citrus Vodka reach past an empty generic bottle to
    the Absolut Citron sitting in the next dispenser.

    An exact match still wins while it has anything left: asking for Eagle Rare
    when Eagle Rare is loaded pours Eagle Rare. Failing that, a category falls
    through to the most-preferred thing loaded beneath it.

    The reverse is deliberately not done -- a recipe naming a specific product
    is a choice, and quietly pouring a generic in its place would undo it. An
    empty bottle of the named product means the drink cannot be made, not that
    something else will stand in.
    """
    if ingredient is None:
        return None

    if ingredient.id in dispensers:
        return ingredient

    for child in _descendants(ingredient):
        if child.id in dispensers:
            return child

    return None


def satisfied_by(ingredient):
    """Every ingredient a recipe could name and have `ingredient` poured for.

    Itself, then upwards while each step is allowed to substitute -- so a
    loaded Eagle Rare answers for Bourbon and for Whiskey. Stops at the first
    cut edge, which is what keeps a citrus vodka from answering for plain
    vodka.

    The mirror of _descendants, and the direction the menu is built in: the
    question there is what this bottle can make, not what that recipe can use.
    """
    out = [ingredient.id]
    seen = {ingredient.id}
    node = ingredient

    while node.can_substitute:
        parent = getattr(node, 'parent', None)
        if parent is None or parent.id in seen:
            break
        seen.add(parent.id)
        out.append(parent.id)
        node = parent

    return out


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
