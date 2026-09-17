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
    # Allowed -- you can plumb two bottles of the same thing. The ingredient
    # appears once whichever way, because this map answers what can be made;
    # which of the two pumps runs is settled later, at pour time.
    from bartendro.view.ws.drink import _dispenser_map

    stocked.post('/ws/dispensers/save', json=[{"id": 1, "ingredient_id": 11}])
    assert loaded() == {1: 11, 2: 11, 3: 4}
    assert sorted(_dispenser_map()) == [4, 11]


class HandStub:
    """A driver that records what it was told and claims no hardware.

    Only the three calls running a pump by hand makes. Enough to get past the
    driver and see what the endpoint decided, which is the part under test.
    """

    def __init__(self):
        self.said = []

    def set_motor_direction(self, index, direction):
        self.said.append(('direction', index, direction))
        return True

    def start(self, index):
        self.said.append(('start', index))
        return True

    def stop(self, index):
        self.said.append(('stop', index))
        return True


@pytest.fixture
def hands(stocked, monkeypatch):
    """The same bar with a driver that answers."""
    from bartendro import app

    monkeypatch.setattr(app, 'driver', HandStub(), raising=False)
    return stocked


# --- running a pump by hand ---------------------------------------------------
#
# The one pour on that page nobody counts: `drew` ignores a hand-run pump,
# because the machine cannot know how long the button was held. So a bottle
# emptied this way leaves a count saying it is full, and it is behind a switch.

def test_running_a_pump_by_hand_is_off_by_default(stocked):
    assert stocked.post('/ws/dispenser/1/on').status_code == 403
    assert stocked.post('/ws/dispenser/1/on/reverse').status_code == 403


def test_the_switch_is_what_opens_it(hands, options):
    """Enforced here and not only hidden on the screen: a button nobody can
    see is not a permission."""
    options.manual_pump_control = True

    assert hands.post('/ws/dispenser/1/on').status_code == 200
    assert hands.post('/ws/dispenser/1/on/reverse').status_code == 200


def test_stopping_one_is_never_refused(hands, options):
    """Whatever the switch says. Turning it off while a pump is running would
    otherwise leave a pump running and no way to stop it, and there is no
    reading of the setting under which that is what somebody meant."""
    options.manual_pump_control = True
    hands.post('/ws/dispenser/1/on')
    options.manual_pump_control = False

    assert hands.post('/ws/dispenser/1/off').status_code == 200


def test_the_measured_ones_are_not_behind_it(hands):
    """A test dispense knows its millilitres, so it is counted -- and stays
    available to whoever is working the bar. It is not refused with the switch
    off, which is the whole distinction."""
    assert hands.post('/ws/dispenser/1/test').status_code != 403
