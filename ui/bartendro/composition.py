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
from bartendro.model.ingredient_component import (
    SHARE_AND, SHARE_OR, SHARE_AND_OR)


def plan(ingredient, dispensers, ml):
    """What to pour for `ingredient`, as [(ingredient, ml), ...], or None.

    None means it cannot be delivered at all -- not loaded, nothing under it
    loaded, and not makeable from what is. Callers treat that as a missing
    ingredient, which is what it is.
    """
    if ingredient is None:
        return None
    return _deliver(ingredient, dispensers, ml, seen=frozenset())


def can_make(ingredient, available_ids):
    """Whether `ingredient` could be made from a set of loaded ingredient ids.

    Kept separate from plan() because the menu asks in bulk, against a set it
    has already gathered, with no volume in mind yet.
    """
    if ingredient is None:
        return False
    return _reachable(ingredient, set(available_ids), seen=frozenset())


def _deliver(node, dispensers, ml, seen):
    """What to pour for one thing: itself, a substitute, or its recipe."""
    poured = substitution.resolve(node, dispensers)
    if poured is not None:
        return [(poured, float(ml))]
    return _compose(node, dispensers, ml, seen)


def _groups(components):
    """Alternatives gathered together, everything else standing alone.

    In written order, so a recipe reads the way it was typed.
    """
    out = []
    seen = {}
    for component in components:
        key = component.share_group or 0
        if key and key in seen:
            out[seen[key]].append(component)
            continue
        if key:
            seen[key] = len(out)
        out.append([component])
    return out


def _compose(ingredient, dispensers, ml, seen):
    if ingredient.id in seen or not ingredient.components:
        return None
    seen = seen | {ingredient.id}

    wanted = [c for c in ingredient.components if float(c.parts or 0) > 0]
    if not wanted:
        return None

    # Worked out per group before anything is shared, because how much of the
    # mix a group accounts for can depend on what is loaded: an "or" group is
    # only as big as the row that answers it.
    portions = []
    for members in _groups(wanted):
        portion = _portion(members, dispensers, seen)
        if portion is None:
            # A part with nothing to answer for it, and the thing cannot be
            # made. Pouring three of its four ingredients would be a different
            # drink, served without comment.
            return None
        portions.append(portion)

    total = sum(parts for parts, _ in portions)
    if total <= 0:
        return None

    out = []
    for parts, contributions in portions:
        share = float(ml) * (parts / total)
        weight = sum(w for w, _ in contributions)
        for w, unit in contributions:
            amount = share * (w / weight)
            out.extend((target, unit_ml * amount) for target, unit_ml in unit)

    return out


def _portion(members, dispensers, seen):
    """How much of the mix a group accounts for, and what delivers it.

    Returns (parts, [(weight, unit_plan), ...]) or None. Each unit plan is what
    to pour for one millilitre of that row, so the caller scales rather than
    resolving anything twice -- the plan is linear in the amount.
    """
    mode = (members[0].share_mode or SHARE_AND) if len(members) > 1 else SHARE_AND

    offers = []
    for component in members:
        if component.component is None:
            continue
        unit = _deliver(component.component, dispensers, 1.0, seen)
        offers.append((component, unit))

    if mode == SHARE_AND:
        # Every row needed, each with its own share.
        if not offers or any(unit is None for _, unit in offers):
            return None
        return (sum(float(c.parts) for c, _ in offers),
                [(float(c.parts), unit) for c, unit in offers])

    loaded = [(c, unit) for c, unit in offers if unit is not None]
    if not loaded:
        return None

    if mode == SHARE_OR:
        # The first one loaded, in written order, at its own share. The rest
        # are fallbacks and count for nothing while it is there.
        component, unit = loaded[0]
        return (float(component.parts), [(float(component.parts), unit)])

    # SHARE_AND_OR: the group is as big as all of its rows together however
    # many are loaded, and whichever are there divide it between them. That is
    # what leaves a missing row's share to the others.
    return (sum(float(c.parts) for c in members if c.component is not None),
            [(float(c.parts), unit) for c, unit in loaded])


def _reachable(ingredient, available, seen):
    if any(n.id in available for n in substitution.candidates(ingredient)):
        return True

    if ingredient.id in seen or not ingredient.components:
        return False
    seen = seen | {ingredient.id}

    wanted = [c for c in ingredient.components if float(c.parts or 0) > 0]
    if not wanted:
        return False

    def answered(members):
        rows = [c for c in members if c.component is not None]
        if not rows:
            return False
        reached = (_reachable(c.component, available, seen) for c in rows)
        mode = (members[0].share_mode or SHARE_AND) if len(members) > 1 else SHARE_AND
        return all(reached) if mode == SHARE_AND else any(reached)

    return all(answered(members) for members in _groups(wanted))
