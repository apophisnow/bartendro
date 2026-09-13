# -*- coding: utf-8 -*-
"""Making an ingredient out of the ones that are actually loaded.

Sweet and sour is equal parts simple syrup and citrus. A bar with syrup, lemon
and lime plumbed in can make it in the glass, and should, rather than calling
every sour unmakeable because no bottle is labelled "sweet and sour".

Kept apart from substitution because it answers a different question. A
substitute stands in one for one -- pour the Eagle Rare where the recipe said
Bourbon. A composition turns one line into several pours in proportion, and
only when the thing itself is not loaded: a bottle of sweet and sour on the
shelf beats making it, every time.
"""
from bartendro import substitution


def plan(ingredient, dispensers, ml):
    """What to pour for `ingredient`, as [(ingredient, ml), ...], or None.

    None means it cannot be delivered at all -- not loaded, nothing under it
    loaded, and not makeable from what is. Callers treat that as a missing
    ingredient, which is what it is.
    """
    if ingredient is None:
        return None
    return _deliver(ingredient, dispensers, ml, seen=frozenset(), split=False)


def can_make(ingredient, available_ids):
    """Whether `ingredient` could be made from a set of loaded ingredient ids.

    Kept separate from plan() because the menu asks in bulk, against a set it
    has already gathered, with no volume in mind yet.
    """
    if ingredient is None:
        return False
    return _reachable(ingredient, set(available_ids), seen=frozenset())


def _deliver(node, dispensers, ml, seen, split):
    """One component's share, as pours. None when nothing can provide it."""
    if split:
        # Everything loaded at or under it, sharing the work evenly. Lemon and
        # lime both plumbed is half each; only lemon and lemon does all of it.
        loaded = [n for n in substitution.candidates(node) if n.id in dispensers]
        if not loaded:
            return None
        each = float(ml) / len(loaded)
        return [(n, each) for n in loaded]

    poured = substitution.resolve(node, dispensers)
    if poured is not None:
        return [(poured, float(ml))]

    return _compose(node, dispensers, ml, seen)


def _compose(ingredient, dispensers, ml, seen):
    if ingredient.id in seen or not ingredient.components:
        return None
    seen = seen | {ingredient.id}

    wanted = [c for c in ingredient.components if float(c.parts or 0) > 0]
    total = sum(float(c.parts) for c in wanted)
    if not wanted or total <= 0:
        return None

    out = []
    for component in wanted:
        if component.component is None:
            return None
        share = float(ml) * (float(component.parts) / total)
        pours = _deliver(component.component, dispensers, share, seen, bool(component.split))
        if pours is None:
            # One missing part and the thing cannot be made. Pouring three of
            # its four ingredients would be a different drink, served without
            # comment.
            return None
        out.extend(pours)

    return out


def _reachable(ingredient, available, seen):
    if any(n.id in available for n in substitution.candidates(ingredient)):
        return True

    if ingredient.id in seen or not ingredient.components:
        return False
    seen = seen | {ingredient.id}

    wanted = [c for c in ingredient.components if float(c.parts or 0) > 0]
    if not wanted:
        return False

    return all(c.component is not None and _reachable(c.component, available, seen)
               for c in wanted)
