# -*- coding: utf-8 -*-
"""Not putting more into a glass than it holds.

A glass with a tag in its base can say how big it is, and once the machine
knows both numbers there is no excuse for pouring 340 ml into a 250 ml
tumbler: the difference goes on the bar, and what did land in the glass is
not the drink anybody chose.

The browser has the same figure and warns first, offering the size that does
fit in the proportions that were asked for. What is here is the half that does
not depend on the browser having bothered -- a rule the pumps obey is the only
one that counts.

Capacity is optional throughout. A glass nobody has measured, and nobody
holding a glass at all, both mean the ceiling every machine had before this:
none.
"""
import time
from types import SimpleNamespace

import pytest

from bartendro import app, db
from bartendro.model.dispenser import Dispenser
from bartendro.model.drink import Drink
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.drink_name import DrinkName
from bartendro.model.vessel import Vessel
from bartendro.model.tag import Tag
from bartendro.model.ingredient import Ingredient

EAGLE_RARE = 3
TITOS = 11

SMALL = '04A224B1'        # 250 ml
UNMEASURED = '04A224B2'   # a glass the bar never got round to measuring


@pytest.fixture
def bar(tree, options, globals_stub, client, monkeypatch):
    """A drink, two bottles, a mixer that only remembers, and two glasses."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False
    options.use_liquid_level_sensors = False

    drink = Drink()
    drink.name = DrinkName('Boulevardier', 'Boulevardier')
    drink.desc = ''
    drink.available = True
    drink.popular = False
    db.session.add(drink)
    db.session.flush()
    for ingredient_id in (EAGLE_RARE, TITOS):
        db.session.add(DrinkIngredient(
            drink=drink,
            ingredient=db.session.get(Ingredient, ingredient_id), value=1))

    for number, ingredient_id in enumerate((EAGLE_RARE, TITOS), start=1):
        dispenser = Dispenser(db.session.get(Ingredient, ingredient_id))
        dispenser.id = number
        dispenser.level_state = 1
        db.session.add(dispenser)

    now = int(time.time())
    db.session.add(Vessel(SMALL, 'small', 250, now))
    db.session.add(Vessel(UNMEASURED, 'unmeasured', 0, now))
    db.session.commit()

    poured = []
    monkeypatch.setattr(
        app, 'mixer',
        SimpleNamespace(make_drink=lambda drink_arg, recipe, fast=False: poured.append(recipe)),
        raising=False)

    yield SimpleNamespace(client=client, drink_id=drink.id, poured=poured)
    app.config['LOGIN_DISABLED'] = was_disabled


def pick_up(bar, uid, name='Sam'):
    """Claim a glass, which is also how that person gets logged in."""
    res = bar.client.post('/ws/glasses/claim',
                          json={'nfc_uid': uid, 'name': name})
    assert res.status_code == 200, res.get_json()


def pour(bar, eagle=0, titos=0, batch=False):
    volumes = {}
    if eagle:
        volumes[str(EAGLE_RARE)] = eagle
    if titos:
        volumes[str(TITOS)] = titos
    return bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                           json={'volumes': volumes, 'batch': batch})


# --- the ceiling -------------------------------------------------------------

def test_a_drink_bigger_than_the_glass_is_refused(bar):
    pick_up(bar, SMALL)
    res = pour(bar, eagle=200, titos=150)

    assert res.status_code == 400
    assert bar.poured == [], "and it never reached the pumps"


def test_the_refusal_says_both_numbers(bar):
    """Turned down by a machine that will not say why is worse than turned
    down. The guest is holding the glass; the figures are checkable."""
    pick_up(bar, SMALL)
    message = pour(bar, eagle=200, titos=150).get_data(as_text=True)

    assert '350' in message, "what was asked for"
    assert '225' in message, "what it would have gone into"


def test_a_drink_that_fits_is_poured(bar):
    pick_up(bar, SMALL)
    assert pour(bar, eagle=120, titos=80).status_code == 200
    assert len(bar.poured) == 1


# --- how much of a glass a drink may have ------------------------------------
#
# A shape is measured once, off a jug or off the side of the box, and then
# stamped onto forty tumblers. So the number describes the shape well and any
# particular glass of it only roughly, and a drink poured to the last
# millilitre of it goes on the bar. A tenth is held back unless the bar says
# otherwise. Never on the pumps' own vessels: filling a jug to its capacity is
# what filling a jug means.

def test_a_glass_does_not_take_the_whole_of_what_it_holds(bar):
    """250 into a 250 is what the glass is for and not what a drink is for."""
    pick_up(bar, SMALL)
    assert pour(bar, eagle=150, titos=100).status_code == 400


def test_unless_the_bar_says_its_sizes_are_exact(bar, options):
    """Somebody who measured the glass rather than the shape gets the number
    they typed."""
    options.exact_glass_sizes = True
    pick_up(bar, SMALL)

    assert pour(bar, eagle=150, titos=100).status_code == 200


def test_the_ceiling_is_floored_rather_than_rounded(bar, options):
    """Under the glass, never a millilitre over it: 225 of a 250, and the one
    that is a millilitre more is refused."""
    pick_up(bar, SMALL)
    assert pour(bar, eagle=125, titos=100).status_code == 200
    assert pour(bar, eagle=126, titos=100).status_code == 400


# --- when there is no ceiling ------------------------------------------------

def test_a_glass_nobody_measured_has_no_ceiling(bar):
    pick_up(bar, UNMEASURED)
    assert pour(bar, eagle=400, titos=400).status_code == 200


def test_somebody_holding_no_glass_has_no_ceiling(bar):
    """Most of the evening, on most machines. Pouring into whatever is to
    hand is not something the machine can measure, so it does not try."""
    res = bar.client.post('/ws/glasses/claim',
                          json={'nfc_uid': UNMEASURED, 'name': 'Sam'})
    assert res.status_code == 200
    held = db.session.query(Tag).filter_by(uid=UNMEASURED).one().vessel_id
    db.session.get(Vessel, held).user_id = None
    db.session.commit()

    assert pour(bar, eagle=400, titos=400).status_code == 200


def test_a_batch_is_not_going_in_the_glass(bar):
    """Somebody filling a jug has asked for more than a drink on purpose,
    and the glass in their hand is not where it is going."""
    pick_up(bar, SMALL)
    assert pour(bar, eagle=400, titos=400, batch=True).status_code == 200


# --- what the browser is told ------------------------------------------------

def test_the_session_carries_the_capacity(bar):
    """So the menu can say a drink will not fit before it goes anywhere near
    the pumps, rather than after a pour has already failed."""
    pick_up(bar, SMALL)
    session = bar.client.get('/ws/session').get_json()

    # What it will take rather than what it holds, so every screen drawing
    # against this inherits the rule without knowing it.
    assert session['glass_capacity_ml'] == 225


def test_the_session_says_the_whole_glass_where_sizes_are_exact(bar, options):
    options.exact_glass_sizes = True
    pick_up(bar, SMALL)

    assert bar.client.get('/ws/session').get_json()['glass_capacity_ml'] == 250


def test_an_unmeasured_glass_reads_as_no_ceiling(bar):
    pick_up(bar, UNMEASURED)
    assert bar.client.get('/ws/session').get_json()['glass_capacity_ml'] == 0
