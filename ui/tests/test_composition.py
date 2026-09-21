# -*- coding: utf-8 -*-
"""An ingredient made from the ones that are loaded.

Sweet and sour is the case this exists for: equal parts simple syrup and
citrus, where citrus means lemon, or lime, or half of each.
"""
import pytest

from bartendro import composition, db
from bartendro.model.ingredient import Ingredient
from bartendro.model.ingredient_component import IngredientComponent

SYRUP, CITRUS, LEMON, LIME, SOUR, COLA, ORANGE = 20, 21, 22, 23, 24, 25, 26
CITRUS_SHARE = 1


@pytest.fixture
def bar(client):
    """Sweet and sour, written once, as two parts syrup to two parts citrus."""
    def add(id, name, parent=None):
        row = Ingredient(name=name, desc='')
        row.id = id
        row.parent_id = parent
        row.can_substitute = True
        db.session.add(row)

    add(SYRUP, 'Simple Syrup')
    add(CITRUS, 'Citrus Juice')
    add(LEMON, 'Lemon Juice', parent=CITRUS)
    add(LIME, 'Lime Juice', parent=CITRUS)
    add(SOUR, 'Sweet and Sour')
    add(COLA, 'Cola')
    # A citrus juice by any honest classification, and no part of a sour.
    add(ORANGE, 'Orange Juice', parent=CITRUS)
    db.session.flush()

    db.session.add(IngredientComponent(SOUR, SYRUP, parts=2, sequence=0))
    # Lemon and lime, named, sharing two parts between them.
    db.session.add(IngredientComponent(SOUR, LEMON, parts=1, share_group=CITRUS_SHARE,
                                       sequence=1, share_mode='and_or'))
    db.session.add(IngredientComponent(SOUR, LIME, parts=1, share_group=CITRUS_SHARE,
                                       sequence=2, share_mode='and_or'))
    db.session.commit()
    return client


def get(id):
    db.session.expire_all()
    return db.session.get(Ingredient, id)


def loaded(*ids):
    """Stand in for the dispenser map, which is keyed by ingredient id."""
    return {i: object() for i in ids}


def poured(ingredient_id, dispensers, ml=30):
    plan = composition.plan(get(ingredient_id), dispensers, ml)
    if plan is None:
        return None
    return sorted((i.name, round(v, 4)) for i, v in plan)


def test_a_bottle_of_it_beats_making_it(bar):
    # Whatever else is plumbed in. Somebody bought that bottle.
    assert poured(SOUR, loaded(SOUR, SYRUP, LEMON, LIME)) == [('Sweet and Sour', 30)]


def test_syrup_and_one_citrus_make_it_one_to_one(bar):
    assert poured(SOUR, loaded(SYRUP, LEMON)) == [('Lemon Juice', 15), ('Simple Syrup', 15)]


def test_the_other_citrus_does_just_as_well(bar):
    assert poured(SOUR, loaded(SYRUP, LIME)) == [('Lime Juice', 15), ('Simple Syrup', 15)]


def test_both_citrus_share_the_citrus_half(bar):
    # Two parts syrup to one lemon to one lime, which is what the citrus share
    # splitting evenly comes out as.
    assert poured(SOUR, loaded(SYRUP, LEMON, LIME)) == [
        ('Lemon Juice', 7.5), ('Lime Juice', 7.5), ('Simple Syrup', 15)]


def test_the_volume_asked_for_is_the_volume_poured(bar):
    for ml in (30, 45, 7):
        plan = composition.plan(get(SOUR), loaded(SYRUP, LEMON, LIME), ml)
        assert round(sum(v for _, v in plan), 6) == ml


def test_no_citrus_means_no_sweet_and_sour(bar):
    # Pouring the syrup on its own would be a different drink served without
    # comment.
    assert poured(SOUR, loaded(SYRUP)) is None


def test_no_syrup_means_no_sweet_and_sour(bar):
    assert poured(SOUR, loaded(LEMON, LIME)) is None


def test_something_that_is_simply_missing_stays_missing(bar):
    assert poured(COLA, loaded(SYRUP, LEMON)) is None


def test_the_menu_agrees_with_the_pour(bar):
    """Both answers come from the same shape, so they cannot disagree."""
    for ids in [(SYRUP, LEMON), (SYRUP, LIME), (SYRUP, LEMON, LIME), (SOUR,)]:
        assert composition.can_make(get(SOUR), ids) is True
        assert poured(SOUR, loaded(*ids)) is not None
    for ids in [(SYRUP,), (LEMON, LIME), ()]:
        assert composition.can_make(get(SOUR), ids) is False
        assert poured(SOUR, loaded(*ids)) is None


def test_a_citrus_the_mix_never_named_stays_out_of_it(bar):
    """Orange juice is a citrus juice. It is not a sweet and sour.

    The tree says what a thing is; a mix says what goes into it. Borrowing the
    first to answer the second put orange in every sour the moment someone
    filed it where it honestly belongs.
    """
    assert poured(SOUR, loaded(SYRUP, LEMON, LIME, ORANGE)) == [
        ('Lemon Juice', 7.5), ('Lime Juice', 7.5), ('Simple Syrup', 15)]


def test_orange_alone_cannot_stand_in_for_the_sour_citrus(bar):
    assert poured(SOUR, loaded(SYRUP, ORANGE)) is None
    assert composition.can_make(get(SOUR), (SYRUP, ORANGE)) is False


def test_alternatives_can_be_weighted_against_each_other(bar):
    """Every row is parts of the whole, grouped or not.

    Lemon raised to two makes the mix 2 syrup : 2 lemon : 1 lime -- five parts,
    not four. Grouping does not fence a share off from the rest of the recipe;
    it says only that these rows cover for each other.
    """
    for row in list(get(SOUR).components):
        if row.component_id == LEMON:
            row.parts = 2
    db.session.commit()

    assert poured(SOUR, loaded(SYRUP, LEMON, LIME), ml=60) == [
        ('Lemon Juice', 24), ('Lime Juice', 12), ('Simple Syrup', 24)]


def test_a_missing_alternative_leaves_its_share_to_the_others(bar):
    """Which is what keeps the sour a sour when only one citrus is loaded."""
    for row in list(get(SOUR).components):
        if row.component_id == LEMON:
            row.parts = 2
    db.session.commit()

    # Lemon covers the whole citrus share: three parts of five.
    assert poured(SOUR, loaded(SYRUP, LEMON), ml=50) == [
        ('Lemon Juice', 30), ('Simple Syrup', 20)]


def test_a_mix_of_a_mix_is_made_too(bar):
    """A component that is itself made from things gets made as well."""
    punch = Ingredient(name='House Punch', desc='')
    punch.id = 30
    db.session.add(punch)
    db.session.flush()
    db.session.add(IngredientComponent(30, SOUR, parts=1, sequence=0))
    db.session.add(IngredientComponent(30, COLA, parts=1, sequence=1))
    db.session.commit()

    assert poured(30, loaded(SYRUP, LEMON, COLA), ml=40) == [
        ('Cola', 20), ('Lemon Juice', 10), ('Simple Syrup', 10)]


def test_a_mix_that_contains_itself_does_not_hang(bar):
    """The editor should refuse it; the resolver must not depend on that."""
    db.session.add(IngredientComponent(SOUR, SOUR, parts=1, sequence=2))
    db.session.commit()
    assert poured(SOUR, loaded(SYRUP, LEMON)) is None
    assert composition.can_make(get(SOUR), (SYRUP, LEMON)) is False


def test_a_component_with_no_parts_is_ignored(bar):
    db.session.add(IngredientComponent(SOUR, COLA, parts=0, sequence=9))
    db.session.commit()
    assert poured(SOUR, loaded(SYRUP, LEMON)) == [('Lemon Juice', 15), ('Simple Syrup', 15)]


def test_an_ingredient_with_no_recipe_is_not_a_mix(bar):
    assert composition.can_make(get(COLA), (SYRUP, LEMON)) is False


# --- through the endpoints a drink actually uses ---------------------------

@pytest.fixture
def sour_on_the_menu(bar, options, globals_stub, monkeypatch):
    """A Whiskey Sour whose recipe asks for sweet and sour, and a fake mixer."""
    from types import SimpleNamespace
    from bartendro import app
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.drink import Drink
    from bartendro.model.drink_ingredient import DrinkIngredient
    from bartendro.model.drink_name import DrinkName
    from bartendro.model.units import UNIT_ML

    whiskey = Ingredient(name='Whiskey', desc='')
    whiskey.id = 40
    db.session.add(whiskey)
    db.session.flush()

    drink = Drink()
    drink.name = DrinkName('Whiskey Sour', 'whiskey sour')
    drink.desc = ''
    drink.available = True
    drink.popular = False
    db.session.add(drink)
    db.session.flush()
    db.session.add(DrinkIngredient(drink=drink, ingredient=whiskey, value=60, unit=UNIT_ML))
    db.session.add(DrinkIngredient(drink=drink,
                                   ingredient=db.session.get(Ingredient, SOUR),
                                   value=30, unit=UNIT_ML))

    for number, ingredient_id in enumerate((40, SYRUP, LEMON, LIME), start=1):
        d = Dispenser(db.session.get(Ingredient, ingredient_id))
        d.id = number
        d.level_state = 1
        db.session.add(d)
    db.session.commit()

    poured_recipes = []
    monkeypatch.setattr(app, 'mixer', SimpleNamespace(
        make_drink=lambda drink_id, recipe, fast=False: poured_recipes.append(recipe)),
        raising=False)
    return SimpleNamespace(client=bar, drink_id=drink.id, poured=poured_recipes)


def test_a_sour_reads_as_makeable_without_a_bottle_of_sweet_and_sour(sour_on_the_menu):
    rows = sour_on_the_menu.client.get('/ws/drinks').get_json()
    sour = next(d for d in rows if d['name'] == 'Whiskey Sour')
    line = next(i for i in sour['ingredients'] if i['name'] == 'Sweet and Sour')

    assert line['role'] == 'machine'
    assert line['poured_as'] is None, "not a substitute -- it is being made"
    assert [(m['name'], m['ml']) for m in sorted(line['made_from'], key=lambda m: m['name'])] == [
        ('Lemon Juice', 7.5), ('Lime Juice', 7.5), ('Simple Syrup', 15.0)]


def test_pouring_one_sends_the_parts_to_their_own_dispensers(sour_on_the_menu):
    res = sour_on_the_menu.client.post(
        '/ws/drink/%d/pour' % sour_on_the_menu.drink_id,
        json={'volumes': {'40': 60, str(SOUR): 30}})
    assert res.status_code == 200

    # 60 whiskey, and the 30 of sweet and sour split 15/7.5/7.5 -- which has
    # to come to 30 once it is in whole millilitres, not 31.
    from bartendro.mixer import TICKS_PER_ML

    poured = sour_on_the_menu.poured[0]
    assert poured[40] == 60
    # The parts come to the 30 that was asked for, to the nearest tick -- which
    # is finer than a millilitre, so the two citrus need not be whole numbers.
    assert round(poured[SYRUP] + poured[LEMON] + poured[LIME], 6) == round(
        int(round(30 * TICKS_PER_ML)) / TICKS_PER_ML, 6)
    assert abs(poured[LEMON] - poured[LIME]) <= 1 / TICKS_PER_ML + 1e-9


def test_a_sour_goes_off_the_menu_when_the_syrup_runs_out(sour_on_the_menu):
    from bartendro.model.dispenser import Dispenser

    db.session.get(Dispenser, 2).level_state = 0  # the syrup
    db.session.commit()

    rows = sour_on_the_menu.client.get('/ws/drinks').get_json()
    sour = next(d for d in rows if d['name'] == 'Whiskey Sour')
    line = next(i for i in sour['ingredients'] if i['name'] == 'Sweet and Sour')
    assert line['role'] == 'missing'


def test_a_mix_pours_what_it_was_asked_for_to_the_nearest_tick(bar):
    """Rounding each part to a whole millilitre turns 30 ml into 31.

    A tick is what the pumps actually turn in, so it is what the pieces have
    to add up in -- and it is nearly three times finer than a millilitre.
    """
    from bartendro.mixer import TICKS_PER_ML
    from bartendro.view.ws.drink import _shared_ml

    for ml in range(1, 120):
        plan = composition.plan(get(SOUR), loaded(SYRUP, LEMON, LIME), ml)
        ticks = sum(round(v * TICKS_PER_ML) for _, v in _shared_ml(plan, ml))
        assert ticks == int(round(ml * TICKS_PER_ML)), ml


def test_a_single_pour_is_left_as_it_was_asked_for(bar):
    from bartendro.view.ws.drink import _shared_ml

    plan = composition.plan(get(SOUR), loaded(SOUR), 30)
    assert [(i.name, v) for i, v in _shared_ml(plan, 30)] == [('Sweet and Sour', 30.0)]


def test_the_pieces_are_whole_ticks(bar):
    """Asking for a third of a tick and hoping is not accuracy."""
    from bartendro.mixer import TICKS_PER_ML
    from bartendro.view.ws.drink import _shared_ml

    plan = composition.plan(get(SOUR), loaded(SYRUP, LEMON, LIME), 30)
    for _, value in _shared_ml(plan, 30):
        assert abs(value * TICKS_PER_ML - round(value * TICKS_PER_ML)) < 1e-9


# --- writing a mix ---------------------------------------------------------

def components(client, id):
    return [i for i in client.get('/ws/ingredients').get_json() if i['id'] == id][0]['components']


def test_a_recipe_can_be_written_and_read_back(bar):
    res = bar.post('/ws/ingredients/%d/components' % COLA,
                   json=[{'component_id': SYRUP, 'parts': 1},
                         {'component_id': LEMON, 'parts': 3, 'share_group': 4,
                          'share_mode': 'or'}])
    assert res.status_code == 200
    assert [(c['component_id'], c['parts'], c['share_group'], c['share_mode'])
            for c in components(bar, COLA)] == [(SYRUP, 1.0, 0, 'and'), (LEMON, 3.0, 4, 'or')]


def test_an_empty_recipe_makes_it_an_ordinary_ingredient_again(bar):
    assert bar.post('/ws/ingredients/%d/components' % SOUR, json=[]).status_code == 200
    assert components(bar, SOUR) == []
    assert composition.can_make(get(SOUR), (SYRUP, LEMON)) is False


def test_a_mix_cannot_be_made_from_itself(bar):
    res = bar.post('/ws/ingredients/%d/components' % SOUR,
                   json=[{'component_id': SOUR, 'parts': 1}])
    assert res.status_code == 400
    assert 'cannot go into it' in res.get_data(as_text=True)


def test_nor_from_something_that_is_made_from_it(bar):
    bar.post('/ws/ingredients/%d/components' % COLA, json=[{'component_id': SOUR, 'parts': 1}])
    res = bar.post('/ws/ingredients/%d/components' % SOUR, json=[{'component_id': COLA, 'parts': 1}])
    assert res.status_code == 400


def test_the_same_thing_cannot_be_listed_twice(bar):
    res = bar.post('/ws/ingredients/%d/components' % COLA,
                   json=[{'component_id': SYRUP, 'parts': 1},
                         {'component_id': SYRUP, 'parts': 2}])
    assert res.status_code == 400
    assert 'listed twice' in res.get_data(as_text=True)


def test_a_share_of_nothing_is_refused(bar):
    res = bar.post('/ws/ingredients/%d/components' % COLA,
                   json=[{'component_id': SYRUP, 'parts': 0}])
    assert res.status_code == 400


def test_an_unknown_component_is_refused(bar):
    assert bar.post('/ws/ingredients/%d/components' % COLA,
                    json=[{'component_id': 99999, 'parts': 1}]).status_code == 400


# --- which kind of "or" a group means --------------------------------------

def set_mode(mode):
    for row in get(SOUR).components:
        if row.share_group:
            row.share_mode = mode
    db.session.commit()


def test_and_or_uses_whichever_are_there(bar):
    set_mode('and_or')
    assert poured(SOUR, loaded(SYRUP, LEMON, LIME)) == [
        ('Lemon Juice', 7.5), ('Lime Juice', 7.5), ('Simple Syrup', 15)]
    assert poured(SOUR, loaded(SYRUP, LEMON)) == [('Lemon Juice', 15), ('Simple Syrup', 15)]


def test_or_takes_the_first_one_loaded_and_nothing_else(bar):
    set_mode('or')
    # Both there: lemon is written first, so lemon it is -- at its own share,
    # which leaves the mix two parts syrup to one of lemon.
    assert poured(SOUR, loaded(SYRUP, LEMON, LIME), ml=30) == [
        ('Lemon Juice', 10), ('Simple Syrup', 20)]


def test_or_falls_through_when_the_first_is_missing(bar):
    set_mode('or')
    assert poured(SOUR, loaded(SYRUP, LIME), ml=30) == [
        ('Lime Juice', 10), ('Simple Syrup', 20)]


def test_or_still_needs_one_of_them(bar):
    set_mode('or')
    assert poured(SOUR, loaded(SYRUP)) is None
    assert composition.can_make(get(SOUR), (SYRUP,)) is False


def test_and_requires_every_one_of_them(bar):
    set_mode('and')
    assert poured(SOUR, loaded(SYRUP, LEMON, LIME)) == [
        ('Lemon Juice', 7.5), ('Lime Juice', 7.5), ('Simple Syrup', 15)]

    # One missing and there is no mix, however much of the other is loaded.
    assert poured(SOUR, loaded(SYRUP, LEMON)) is None
    assert composition.can_make(get(SOUR), (SYRUP, LEMON)) is False


def test_the_three_modes_differ_exactly_where_they_should(bar):
    """The whole reason for asking which kind of "or" is meant.

    With both citrus loaded, `and` and `and_or` are the same drink and `or`
    is not -- it takes lemon alone at lemon's share, leaving a mix of two
    parts syrup to one.

    With only lemon, `and` makes nothing. The other two both make something,
    and they still differ: `and_or` gives lemon the whole citrus share and
    keeps the sour as sour as it was meant to be, while `or` is plain
    substitution and pours lemon's own part.
    """
    both, one = loaded(SYRUP, LEMON, LIME), loaded(SYRUP, LEMON)

    set_mode('and')
    and_both, and_one = poured(SOUR, both), poured(SOUR, one)
    set_mode('and_or')
    any_both, any_one = poured(SOUR, both), poured(SOUR, one)
    set_mode('or')
    or_both, or_one = poured(SOUR, both), poured(SOUR, one)

    assert and_both == any_both == [
        ('Lemon Juice', 7.5), ('Lime Juice', 7.5), ('Simple Syrup', 15)]
    assert or_both == [('Lemon Juice', 10), ('Simple Syrup', 20)]

    assert and_one is None
    assert any_one == [('Lemon Juice', 15), ('Simple Syrup', 15)]
    assert or_one == [('Lemon Juice', 10), ('Simple Syrup', 20)]


def test_the_menu_agrees_with_the_pour_in_every_mode(bar):
    for mode in ('and', 'or', 'and_or'):
        set_mode(mode)
        for ids in [(SYRUP, LEMON), (SYRUP, LIME), (SYRUP, LEMON, LIME), (SYRUP,), (LEMON,)]:
            assert composition.can_make(get(SOUR), ids) is (poured(SOUR, loaded(*ids)) is not None), \
                (mode, ids)


# --- a bottle of the mix, and what happens when it runs dry -----------------

@pytest.fixture
def bottled(sour_on_the_menu):
    """A fifth dispenser holding actual sweet and sour, alongside the parts."""
    from bartendro.model.dispenser import Dispenser

    d = Dispenser(db.session.get(Ingredient, SOUR))
    d.id = 5
    d.level_state = 1
    db.session.add(d)
    db.session.commit()
    return sour_on_the_menu


def line_of(client, drink_id, name='Sweet and Sour'):
    drink = next(d for d in client.get('/ws/drinks').get_json() if d['id'] == drink_id)
    return next(i for i in drink['ingredients'] if i['name'] == name)


def test_the_bottle_is_used_while_it_has_anything_in_it(bottled):
    line = line_of(bottled.client, bottled.drink_id)
    assert line['role'] == 'machine'
    assert line['made_from'] is None, "poured, not made"


def test_it_is_made_from_the_parts_once_the_bottle_is_empty(bottled):
    """Somebody bought that bottle, so it goes first -- but an empty one must
    not take the drink down while everything to make more is plumbed in."""
    from bartendro.model.dispenser import Dispenser

    db.session.get(Dispenser, 5).level_state = 0
    db.session.commit()

    line = line_of(bottled.client, bottled.drink_id)
    assert line['role'] == 'machine'
    assert [m['name'] for m in sorted(line['made_from'], key=lambda m: m['name'])] == [
        'Lemon Juice', 'Lime Juice', 'Simple Syrup']


def test_the_drink_only_goes_off_when_neither_is_possible(bottled):
    from bartendro.model.dispenser import Dispenser

    db.session.get(Dispenser, 5).level_state = 0  # the mix
    db.session.get(Dispenser, 2).level_state = 0  # the syrup
    db.session.commit()

    assert line_of(bottled.client, bottled.drink_id)['role'] == 'missing'


def test_an_empty_bottle_of_the_mix_still_pours_the_parts(bottled):
    from bartendro.model.dispenser import Dispenser

    db.session.get(Dispenser, 5).level_state = 0
    db.session.commit()

    res = bottled.client.post('/ws/drink/%d/pour' % bottled.drink_id,
                              json={'volumes': {'40': 60, str(SOUR): 30}})
    assert res.status_code == 200
    poured_recipe = bottled.poured[0]
    assert SOUR not in poured_recipe
    assert {SYRUP, LEMON, LIME} <= set(poured_recipe)
