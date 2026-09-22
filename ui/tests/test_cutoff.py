# -*- coding: utf-8 -*-
"""What the bar's own limit does and does not stop.

A cutoff is about alcohol, so a pour carrying none was never what anybody was
cut off from: water, a soda, a virgin drink all go through, and somebody who
has had enough can still order for themselves rather than pressing buttons
that all say no.

It is one rule and it is read off the strengths of what is about to be poured,
which is also what makes it safe to build on. The browser's "a cut-off guest
gets this instead" pours whatever the bar named through this same endpoint: if
that has alcohol in it, this refuses it exactly as it refused the drink it was
standing in for.
"""
import time
from types import SimpleNamespace

import pytest

from bartendro import app, db
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient
from bartendro.model.pour import Pour, PourIngredient
from bartendro.model.user import User, ROLE_GUEST

VODKA = 10
TITOS = 11
WATER = 90
JUICE = 91


@pytest.fixture
def bar(tree, options, globals_stub, client, monkeypatch):
    """A machine with a spirit, a water and a juice on it.

    Real login checks, because a cutoff is about a particular person: with
    them off nobody is authenticated, `cut_off` has nobody to look up and the
    refusals under test never happen at all.
    """
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    options.use_liquid_level_sensors = False
    options.drink_size = 150
    options.shot_size = 44
    options.bac_cutoff = 0.05
    options.must_login_to_dispense = False

    db.session.get(Ingredient, TITOS).abv = 40

    for number, (ingredient_id, name, abv) in enumerate(
            ((TITOS, None, 40), (WATER, 'Water', 0), (JUICE, 'Orange Juice', 0)),
            start=1):
        if name is not None:
            ingredient = Ingredient(name=name, desc='')
            ingredient.id = ingredient_id
            ingredient.abv = abv
            db.session.add(ingredient)
        else:
            ingredient = db.session.get(Ingredient, ingredient_id)
        dispenser = Dispenser(ingredient)
        dispenser.id = number
        dispenser.level_state = 1
        db.session.add(dispenser)
    db.session.commit()

    poured = []
    monkeypatch.setattr(
        app, 'mixer',
        SimpleNamespace(make_drink=lambda drink, recipe, fast=False: poured.append(dict(recipe)),
                        dispense_shot=lambda d, ml: poured.append({d.ingredient_id: ml}),
                        check_levels=lambda: None),
        raising=False)
    yield SimpleNamespace(client=client, poured=poured, options=options)
    app.config['LOGIN_DISABLED'] = was_disabled


def drunk(bar, bac_over=True):
    """Log in a guest and put enough ethanol in the log to cut them off."""
    guest = User('sam', ROLE_GUEST, int(time.time()))
    guest.id = 500
    guest.set_password('x')
    db.session.add(guest)
    db.session.commit()

    if bac_over:
        # One large measure of spirit, a moment ago. The estimate reads well
        # over the 0.05 this bar stops at.
        pour = Pour(time=int(time.time()), drink_id=None, drink_name='',
                    size_ml=300, vessel_id=None, user_id=guest.id)
        db.session.add(pour)
        db.session.flush()
        db.session.add(PourIngredient(pour_id=pour.id, ingredient_id=TITOS,
                                      ml=300, abv=40, cost=None,
                                      dispenser_id=1))
        db.session.commit()

    assert bar.client.post('/ws/session',
                           json={'name': 'sam', 'password': 'x'}).status_code == 200
    return guest


def pour(bar, volumes):
    # Drink 0 is a pour with no recipe behind it, which is what a menu card
    # sends once the browser has worked out the volumes.
    return bar.client.post('/ws/drink/0/pour', json={'volumes': volumes})


# --- what a cutoff still lets through -----------------------------------------

def test_a_drink_with_alcohol_in_it_is_refused(bar):
    drunk(bar)

    res = pour(bar, {str(TITOS): 44})

    assert res.status_code == 403
    assert 'stopped serving' in res.get_json()['message']
    assert bar.poured == []


def test_a_glass_of_water_is_not_what_anybody_was_cut_off_from(bar):
    drunk(bar)

    res = pour(bar, {str(WATER): 150})

    assert res.status_code == 200
    assert bar.poured == [{WATER: 150}]


def test_a_virgin_drink_goes_through_line_by_line(bar):
    """No list to keep: every line carries no alcohol, so the drink does not."""
    drunk(bar)

    res = pour(bar, {str(WATER): 100, str(JUICE): 50})

    assert res.status_code == 200
    assert bar.poured == [{WATER: 100, JUICE: 50}]


def test_one_alcoholic_line_is_enough_to_refuse_the_whole_drink(bar):
    drunk(bar)

    res = pour(bar, {str(JUICE): 100, str(TITOS): 44})

    assert res.status_code == 403
    assert bar.poured == []


def test_a_sober_guest_is_poured_whatever_they_asked_for(bar):
    """The refusal has to be about the estimate and not about being cautious."""
    drunk(bar, bac_over=False)

    assert pour(bar, {str(TITOS): 44}).status_code == 200


def test_a_shot_of_something_soft_goes_through_too(bar):
    """The rule belongs to the pour, not to the list that led to it."""
    drunk(bar)

    assert bar.client.post('/ws/shots/%d' % WATER).status_code == 200
    assert bar.poured == [{WATER: 44}]


def test_a_shot_of_spirit_does_not(bar):
    drunk(bar)

    assert bar.client.post('/ws/shots/%d' % TITOS).status_code == 403
    assert bar.poured == []
