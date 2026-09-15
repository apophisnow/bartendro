# -*- coding: utf-8 -*-
"""What has been poured, in the order it was poured.

The reports next door answer "how much". This answers "what happened", and the
interesting half of it is who may ask: a guest may read their own evening and
nobody else's, and must not be able to reach somebody else's by changing a
number in the address.
"""
import time

import pytest

from bartendro import app, db
from bartendro.model.ingredient import Ingredient
from bartendro.model.pour import Pour, PourIngredient
from bartendro.model.user import User, ROLE_ADMIN, ROLE_GUEST, ROLE_STAFF

NOW = int(time.time())
HOUR = 3600


@pytest.fixture
def evening(client):
    """Two guests and a night's drinking, plus one pour nobody claimed."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    gin = Ingredient(name='Gin', desc='')
    gin.id = 1
    db.session.add(gin)

    for name, role, password in (('karl', ROLE_ADMIN, 'boozemeup'),
                                 ('jo', ROLE_STAFF, 'pumps'),
                                 ('sam', ROLE_GUEST, None),
                                 ('robin', ROLE_GUEST, None)):
        user = User(name, role, NOW)
        user.set_password(password)
        db.session.add(user)
    db.session.commit()

    people = {u.name: u.id for u in db.session.query(User).all()}

    def pour(when, name, size, who):
        row = Pour(time=when, drink_id=None, drink_name=name, size_ml=size,
                   user_id=who)
        db.session.add(row)
        db.session.flush()
        db.session.add(PourIngredient(pour_id=row.id, ingredient_id=1, ml=size))
        return row

    pour(NOW - 3 * HOUR, 'Martini', 90, people['sam'])
    pour(NOW - 2 * HOUR, 'Negroni', 90, people['robin'])
    pour(NOW - HOUR, 'Martini', 90, people['sam'])
    # Nobody swiped for this one, which is an ordinary thing.
    pour(NOW - 30, '', 44, None)
    db.session.commit()

    yield client, people
    app.config['LOGIN_DISABLED'] = was_disabled


def login(client, name, password):
    return client.post('/ws/session', json={'name': name, 'password': password})


def names(body):
    return [p['drink_name'] for p in body['pours']]


# --- your own evening ----------------------------------------------------------

def test_nobody_logged_in_has_no_history(evening):
    client, _ = evening
    assert client.get('/ws/pours/me').status_code == 401


def test_a_guest_sees_their_own_drinks_newest_first(evening):
    client, people = evening
    db.session.get(User, people['sam']).set_password('x')
    db.session.commit()
    login(client, 'sam', 'x')

    body = client.get('/ws/pours/me').get_json()
    assert names(body) == ['Martini', 'Martini']
    assert all(p['user'] == 'sam' for p in body['pours'])
    assert body['pours'][0]['time'] > body['pours'][1]['time'], "newest first"


def test_a_guest_cannot_see_anybody_else(evening):
    """The reason "me" is its own address rather than a number to pass."""
    client, people = evening
    db.session.get(User, people['sam']).set_password('x')
    db.session.commit()
    login(client, 'sam', 'x')

    # There is nowhere to put somebody else's id: the staff endpoint refuses.
    assert client.get('/ws/pours?user_id=%d' % people['robin']).status_code == 403
    # And the one they may ask ignores the question entirely.
    body = client.get('/ws/pours/me?user_id=%d' % people['robin']).get_json()
    assert names(body) == ['Martini', 'Martini']


def test_what_went_into_the_glass_comes_with_it(evening):
    client, people = evening
    db.session.get(User, people['sam']).set_password('x')
    db.session.commit()
    login(client, 'sam', 'x')

    lines = client.get('/ws/pours/me').get_json()['pours'][0]['ingredients']
    assert [(i['name'], i['ml']) for i in lines] == [('Gin', 90)]


# --- the orders log ------------------------------------------------------------

def test_a_guest_may_not_read_the_orders(evening):
    client, people = evening
    db.session.get(User, people['sam']).set_password('x')
    db.session.commit()
    login(client, 'sam', 'x')
    assert client.get('/ws/pours').status_code == 403


def test_staff_see_everything_including_what_nobody_claimed(evening):
    """An unattributed pour is a normal thing, not a gap: somebody poured a
    shot without swiping, and the bar still needs to see it went through."""
    client, _ = evening
    login(client, 'jo', 'pumps')

    body = client.get('/ws/pours').get_json()
    assert len(body['pours']) == 4
    unclaimed = body['pours'][0]
    assert unclaimed['drink_name'] == '', "a shot has no recipe name"
    assert unclaimed['user'] == '' and unclaimed['user_id'] == 0


def test_staff_can_filter_to_one_person(evening):
    client, people = evening
    login(client, 'jo', 'pumps')

    body = client.get('/ws/pours?user_id=%d' % people['robin']).get_json()
    assert names(body) == ['Negroni']


def test_a_filter_of_nonsense_is_refused_rather_than_ignored(evening):
    client, _ = evening
    login(client, 'jo', 'pumps')
    assert client.get('/ws/pours?user_id=everyone').status_code == 400
    assert client.get('/ws/pours?limit=lots').status_code == 400
    assert client.get('/ws/pours?limit=0').status_code == 400


def test_a_long_night_says_there_is_more(evening):
    """So a screen can offer to go back further without a second count."""
    client, _ = evening
    login(client, 'jo', 'pumps')

    body = client.get('/ws/pours?limit=2').get_json()
    assert len(body['pours']) == 2
    assert body['more'] is True

    body = client.get('/ws/pours?limit=100').get_json()
    assert body['more'] is False
