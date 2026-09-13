# -*- coding: utf-8 -*-
"""Assigning a bottle to a dispenser, one row at a time.

The screen writes as soon as you pick something rather than collecting changes
behind a save button, so it sends the one row that changed. That is only safe
while a partial request leaves every other dispenser exactly as it was.
"""
import pytest


@pytest.fixture
def stocked(tree):
    """Three dispensers holding Eagle Rare, Tito's and nothing much."""
    from bartendro import db
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.ingredient import Ingredient

    for number, ingredient_id in ((1, 3), (2, 11), (3, 4)):
        dispenser = Dispenser(db.session.get(Ingredient, ingredient_id))
        dispenser.id = number
        db.session.add(dispenser)
    db.session.commit()
    return tree


def loaded():
    from bartendro import db
    from bartendro.model.dispenser import Dispenser

    db.session.expire_all()
    return {d.id: d.ingredient_id
            for d in db.session.query(Dispenser).order_by(Dispenser.id).all()}


def test_one_row_leaves_the_others_alone(stocked):
    res = stocked.post('/ws/dispensers/save', json=[{"id": 2, "ingredient_id": 13}])
    assert res.status_code == 200
    assert loaded() == {1: 3, 2: 13, 3: 4}


def test_the_listing_reports_the_new_bottle(stocked):
    stocked.post('/ws/dispensers/save', json=[{"id": 1, "ingredient_id": 11}])
    rows = stocked.get('/ws/dispensers').get_json()
    assert [(r['id'], r['ingredient_name']) for r in rows] == [
        (1, "Tito's"), (2, "Tito's"), (3, 'Buffalo Trace')]


def test_a_dispenser_that_is_not_there_is_ignored(stocked):
    assert stocked.post('/ws/dispensers/save',
                        json=[{"id": 99, "ingredient_id": 13}]).status_code == 200
    assert loaded() == {1: 3, 2: 11, 3: 4}


def test_several_rows_still_go_together(stocked):
    stocked.post('/ws/dispensers/save',
                 json=[{"id": 1, "ingredient_id": 13}, {"id": 3, "ingredient_id": 11}])
    assert loaded() == {1: 13, 2: 11, 3: 11}


def test_two_dispensers_may_hold_the_same_bottle(stocked):
    # Allowed -- you can plumb two bottles of the same thing -- but only one of
    # them is ever reached for a drink, which is why the screen warns about it.
    from bartendro.view.ws.drink import _dispenser_map

    stocked.post('/ws/dispensers/save', json=[{"id": 1, "ingredient_id": 11}])
    assert loaded() == {1: 11, 2: 11, 3: 4}

    # This is the map every pour resolves against, keyed by ingredient: two
    # dispensers holding one bottle collapse to a single entry.
    reachable = _dispenser_map()
    assert sorted(reachable) == [4, 11]
    assert reachable[11].id == 2, "only one of the two pumps is ever chosen"
