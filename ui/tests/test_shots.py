# -*- coding: utf-8 -*-
"""A shot, poured by whoever is standing at the machine.

Shotbot mode has been a setting since before this file: it was in the options
table, in the settings screen and in the payload the drinks screen reads, and
nothing anywhere acted on it. The reason it could not was that the only lists
of what is plumbed in were staff-only, so a guest at the menu had no way to
find out the machine even had tequila in it.

So the list is public, like the menu and for the same reason: the screen
somebody walks up to is not logged into anything. Whether they may then pour
is the pour's business, and that rule has not moved.
"""
import time
from types import SimpleNamespace

import pytest

from conftest import FakeDriver

from bartendro import app, db
from bartendro.model.dispenser import Dispenser
from bartendro.model.vessel import Vessel
from bartendro.model.ingredient import (Ingredient, TYPE_ALCOHOL,
                                        TYPE_BITTERS)

EAGLE_RARE = 3
TITOS = 11
LEVEL_OUT = 0


@pytest.fixture
def bar(tree, options, globals_stub, client, monkeypatch):
    """Two bottles on the machine and a mixer that only remembers."""
    options.use_liquid_level_sensors = False
    options.shot_size = 44

    for number, ingredient_id in enumerate((EAGLE_RARE, TITOS), start=1):
        ingredient = db.session.get(Ingredient, ingredient_id)
        # Both are spirits. The catalogue fixture does not set a strength, and
        # the shot list shows spirits only.
        ingredient.abv = 40
        dispenser = Dispenser(ingredient)
        dispenser.id = number
        dispenser.level_state = 1
        db.session.add(dispenser)
    db.session.commit()

    poured = []
    monkeypatch.setattr(
        app, 'mixer',
        SimpleNamespace(dispense_shot=lambda d, ml: poured.append((d.id, ml))),
        raising=False)
    return SimpleNamespace(client=client, poured=poured, options=options)


def listed(bar):
    return bar.client.get('/ws/shots').get_json()


# --- what is on offer --------------------------------------------------------

def test_the_list_is_public(bar):
    """The screen somebody walks up to is not logged into anything, which is
    exactly why this could not be offered before."""
    assert bar.client.get('/ws/shots').status_code == 200


def test_it_names_what_is_plumbed_in(bar):
    names = [s['name'] for s in listed(bar)['shots']]

    assert len(names) == 2
    assert all(names), "a bottle with no name on it is not an offer"


def test_the_mixers_are_not_on_it(bar):
    """Nobody walks up to a machine for a shot of cranberry juice, and a list
    with the mixers in it buries the bottles somebody might actually want."""
    juice = db.session.get(Ingredient, TITOS)
    juice.abv = 0
    db.session.commit()

    assert [s['ingredient_id'] for s in listed(bar)['shots']] == [EAGLE_RARE]


def test_it_says_how_big_a_shot_is(bar):
    """So a screen can say so before pouring rather than after."""
    assert listed(bar)['shot_size_ml'] == 44


def test_an_empty_bottle_is_shown_and_not_offered(bar):
    """Greyed out rather than gone: "we have that, it has run out" is an
    answer, where a bottle vanishing looks like the machine forgetting it."""
    bar.options.use_liquid_level_sensors = True
    db.session.get(Dispenser, 1).level_state = LEVEL_OUT
    db.session.commit()

    by_id = {s['ingredient_id']: s for s in listed(bar)['shots']}
    assert by_id[EAGLE_RARE]['available'] is False
    assert by_id[TITOS]['available'] is True


def test_two_bottles_of_the_same_thing_are_one_offer(bar):
    """A bar with two gins on the machine has two pumps and one gin, and
    offering it twice is two identical buttons that do the same thing."""
    second = Dispenser(db.session.get(Ingredient, EAGLE_RARE))
    second.id = 3
    second.level_state = 1
    db.session.add(second)
    db.session.commit()

    ids = [s['ingredient_id'] for s in listed(bar)['shots']]
    assert ids == [EAGLE_RARE, TITOS]


def test_one_empty_bottle_does_not_hide_the_full_one(bar):
    """Pourable if any pump holding it is: the mixer picks which."""
    bar.options.use_liquid_level_sensors = True
    db.session.get(Dispenser, 1).level_state = LEVEL_OUT
    spare = Dispenser(db.session.get(Ingredient, EAGLE_RARE))
    spare.id = 3
    spare.level_state = 1
    db.session.add(spare)
    db.session.commit()

    by_id = {s['ingredient_id']: s for s in listed(bar)['shots']}
    assert by_id[EAGLE_RARE]['available'] is True


def test_an_unplugged_pump_takes_its_own_bottle_off_the_list(bar, monkeypatch):
    """And not its neighbour's.

    `has_dispenser` is asked about a place in the chain, counted from zero,
    where a dispenser's id is counted from one. Asking with the id answered for
    the pump one along, which is wrong in both directions at once: a bottle on
    a dead pump was offered because the next pump was fine.

    Feeling lucky is where that showed: a person reads "Empty" and presses
    something else, and the button that presses for them cannot read.
    """
    monkeypatch.setattr(app, 'driver', FakeDriver(2, missing={0}),
                        raising=False)

    by_id = {s['ingredient_id']: s for s in listed(bar)['shots']}
    assert by_id[EAGLE_RARE]['available'] is False, "its own pump is dead"
    assert by_id[TITOS]['available'] is True


def test_the_last_pump_in_the_chain_is_still_a_pump(bar, monkeypatch):
    """The other direction of the same mistake. The bottle at the end of the
    chain asked about a position one past the end, nothing answered there, and
    a full bottle on a working pump was greyed out all evening."""
    monkeypatch.setattr(app, 'driver', FakeDriver(2), raising=False)

    by_id = {s['ingredient_id']: s for s in listed(bar)['shots']}
    assert by_id[EAGLE_RARE]['available'] is True
    assert by_id[TITOS]['available'] is True


def test_bitters_are_not_a_shot(bar):
    """A kind of bottle, not a flavour. Nobody drinks a measure of Angostura,
    while Campari tastes bitter and is a perfectly good shot -- so `character`
    cannot be what decides this, and `type` is what does."""
    angostura = db.session.get(Ingredient, TITOS)
    angostura.name = 'Angostura Bitters'
    angostura.type = TYPE_BITTERS
    db.session.commit()

    assert [s['ingredient_id'] for s in listed(bar)['shots']] == [EAGLE_RARE]


def test_the_name_is_no_longer_what_decides(bar):
    """It used to be, by matching the word. A bottle called bitters that the
    shelf has not filed as bitters is a bottle somebody may want a measure
    of -- and one filed as bitters is not, whatever it is called."""
    named = db.session.get(Ingredient, TITOS)
    named.name = 'Angostura Bitters'
    named.type = TYPE_ALCOHOL
    db.session.commit()

    assert TITOS in [s['ingredient_id'] for s in listed(bar)['shots']]


def test_a_bottle_filed_under_bitters_is_not_a_shot_either(bar):
    """A bar that keeps a Bitters category and one that spells it out on every
    bottle should get the same answer."""
    category = Ingredient('Bitters')
    category.type = TYPE_BITTERS
    db.session.add(category)
    db.session.flush()
    bottle = db.session.get(Ingredient, TITOS)
    bottle.name = 'Peychaud\'s'
    bottle.parent_id = category.id
    db.session.commit()

    assert [s['ingredient_id'] for s in listed(bar)['shots']] == [EAGLE_RARE]


def test_something_merely_bitter_tasting_is_still_a_shot(bar):
    """Campari is filed as Tart on the real machine, which is exactly why the
    flavour field cannot be trusted with this."""
    campari = db.session.get(Ingredient, TITOS)
    campari.name = 'Campari'
    campari.character = 5  # CHARACTER_BITTER
    db.session.commit()

    ids = [s['ingredient_id'] for s in listed(bar)['shots']]
    assert TITOS in ids


def test_a_bottle_can_be_kept_off_by_hand(bar):
    """The escape hatch. Between them the rules catch the mixers and the
    seasonings, and there is still the syrup that happens to be 20% -- which
    nothing about the bottle says, and somebody behind the bar knows."""
    odd = db.session.get(Ingredient, TITOS)
    odd.exclude_from_shots = True
    db.session.commit()

    assert [s['ingredient_id'] for s in listed(bar)['shots']] == [EAGLE_RARE]


def test_it_is_off_by_default(bar):
    """A new column must not silently change what a bar is offering."""
    assert all(not db.session.get(Ingredient, i).exclude_from_shots
               for i in (EAGLE_RARE, TITOS))
    assert len(listed(bar)['shots']) == 2


def test_excluding_it_does_not_stop_it_going_in_a_drink(bar):
    """It is a statement about shots and nothing else. A syrup kept off the
    list is still a syrup, and the recipes that call for it are unaffected."""
    odd = db.session.get(Ingredient, TITOS)
    odd.exclude_from_shots = True
    db.session.commit()

    res = bar.client.post('/ws/shots/%d' % TITOS)

    assert res.status_code == 200, "the endpoint pours what it is asked for"
    assert bar.poured == [(2, 44)]


def save(bar, **fields):
    """Save an ingredient the way the editor does: the whole row.

    Worth spelling out, because `abv`, `brand`, `desc` and `character` are
    written whether or not they were sent -- a save that names a bottle with
    no brand is saying it has none. A payload carrying only the one field
    being changed therefore clears the other four, and an ingredient whose abv
    it silently zeroed leaves the shots list for the wrong reason entirely.
    """
    body = {'id': TITOS, 'name': "Tito's", 'abv': 40, 'character': 1}
    body.update(fields)
    return bar.client.post('/ws/ingredients/save', json=body)


def test_the_switch_survives_a_save(bar):
    """Through the endpoint the editor uses, because a flag that cannot be set
    from the screen that owns it is not a feature."""
    assert save(bar, exclude_from_shots=True).status_code == 200

    db.session.expire_all()
    assert db.session.get(Ingredient, TITOS).exclude_from_shots is True
    assert [s['ingredient_id'] for s in listed(bar)['shots']] == [EAGLE_RARE]


def test_turning_it_off_again_brings_the_bottle_back(bar):
    """And brings it back for the right reason: still 40% and still on the
    machine, which is what the payload above keeps true."""
    save(bar, exclude_from_shots=True)
    save(bar, exclude_from_shots=False)
    db.session.expire_all()

    assert db.session.get(Ingredient, TITOS).abv == 40
    assert TITOS in [s['ingredient_id'] for s in listed(bar)['shots']]


# --- pouring one -------------------------------------------------------------

def test_a_guest_may_pour_one(bar):
    """The whole point. A machine that pours drinks for anybody has no reason
    to make a shot the one thing that needs a password."""
    bar.options.must_login_to_dispense = False

    res = bar.client.post('/ws/shots/%d' % EAGLE_RARE)

    assert res.status_code == 200
    assert bar.poured == [(1, 44)]


def test_a_bar_that_wants_a_name_still_wants_one(bar):
    """Unchanged, and deliberately: this is the same gate the drinks menu has,
    and making shots the exception would be a hole rather than a feature."""
    bar.options.must_login_to_dispense = True

    assert bar.client.post('/ws/shots/%d' % EAGLE_RARE).status_code == 401
    assert bar.poured == []


def test_nothing_holds_that(bar):
    res = bar.client.post('/ws/shots/999')

    assert res.get_json()['ok'] is False
    assert bar.poured == []


def test_a_shot_too_big_for_the_glass_is_refused(bar):
    """Rarely a problem -- a shot is small -- but a thimble is a glass too,
    and the rule must not depend on which endpoint somebody reached for."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False
    try:
        now = int(time.time())
        db.session.add(Vessel('04A224B9', 'thimble', 20, now))
        db.session.commit()
        bar.client.post('/ws/glasses/claim',
                        json={'nfc_uid': '04A224B9', 'name': 'Sam'})

        res = bar.client.post('/ws/shots/%d' % EAGLE_RARE)

        assert res.status_code == 400
        assert bar.poured == [], "and it never reached the pumps"
    finally:
        app.config['LOGIN_DISABLED'] = was_disabled
