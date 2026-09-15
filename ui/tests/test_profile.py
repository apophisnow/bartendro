# -*- coding: utf-8 -*-
"""Your own account, as opposed to somebody else's.

A guest arrives by tapping a glass: authenticated, with no password and no
face. The point of this is that they can become a person the machine will still
recognise next week -- a photo, an address, and a password that gets their name
back when the glass is in the dishwasher.

Which makes the password rule here the whole of the security story. A glass is
a bearer token: whoever picks it up off the bar is logged in as its owner. So
changing a password that already exists has to prove the old one, or the thing
that exists to survive losing the glass can be taken by finding it.
"""
import time

import pytest

from bartendro import app, db
from bartendro.model.user import User, ROLE_ADMIN, ROLE_GUEST


@pytest.fixture
def bar(client):
    """An admin with a password, and a guest known only by their glass."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    now = int(time.time())
    karl = User('karl', ROLE_ADMIN, now)
    karl.set_password('boozemeup')
    jo = User('jo', ROLE_GUEST, now)
    db.session.add_all([karl, jo])
    db.session.commit()

    yield client
    app.config['LOGIN_DISABLED'] = was_disabled


def claim(client, uid='04A224B1', name='sam', **extra):
    return client.post('/ws/glasses/claim',
                       json=dict(nfc_uid=uid, name=name, **extra))


def me(client):
    return client.get('/ws/users/me')


def save(client, **fields):
    return client.post('/ws/users/me', json=fields)


# --- who may ask --------------------------------------------------------------

def test_nobody_logged_in_has_no_account_to_read(bar):
    assert me(bar).status_code == 401
    assert save(bar, email='x@example.com').status_code == 401


def test_a_glass_is_enough_to_have_an_account(bar):
    """The whole feature: tapping a glass is how a guest comes to exist, and
    they must be able to fill that account in without a password first."""
    claim(bar)
    body = me(bar).get_json()
    assert body['name'] == 'sam'
    assert body['role'] == 'guest'
    assert body['has_password'] is False


# --- the address ---------------------------------------------------------------

def test_an_address_can_be_set_and_changed(bar):
    claim(bar)
    assert save(bar, email='sam@example.com').status_code == 200
    assert me(bar).get_json()['email'] == 'sam@example.com'

    save(bar, email='  sam@work.example  ')
    assert me(bar).get_json()['email'] == 'sam@work.example', "not trimmed"


def test_an_address_can_be_given_when_the_glass_is_claimed(bar):
    claim(bar, email='sam@example.com')
    assert me(bar).get_json()['email'] == 'sam@example.com'


def test_two_people_may_share_an_address(bar):
    """Deliberately not unique. A household, a work address, a typo -- none of
    them is a reason to refuse somebody a drink at a machine they are standing
    in front of, and nothing reads the field anyway."""
    claim(bar, uid='04A224B1', name='sam', email='house@example.com')
    bar.delete('/ws/session')
    assert claim(bar, uid='0FEE1234', name='robin',
                 email='house@example.com').status_code == 200


def test_saving_an_address_does_not_disturb_the_password(bar):
    """An absent field is left alone. Sending only an email must not quietly
    remove the password somebody set a minute ago."""
    claim(bar, password='hunter2')
    save(bar, email='sam@example.com')
    assert me(bar).get_json()['has_password'] is True

    bar.delete('/ws/session')
    assert bar.post('/ws/session',
                    json={'name': 'sam', 'password': 'hunter2'}).status_code == 200


# --- the password --------------------------------------------------------------

def test_a_guest_with_no_password_may_set_one(bar):
    """No secret to prove, because there is no secret yet. This is the
    ordinary case: tapped a glass, now wants to be findable next week."""
    claim(bar)
    assert save(bar, password='hunter2').status_code == 200
    assert me(bar).get_json()['has_password'] is True

    bar.delete('/ws/session')
    assert bar.post('/ws/session',
                    json={'name': 'sam', 'password': 'hunter2'}).status_code == 200


def test_changing_a_password_requires_the_old_one(bar):
    """A glass is a bearer token. Without this, picking somebody's tumbler up
    off the bar would let you take the password that exists precisely so they
    can get their identity back without it."""
    claim(bar, password='hunter2')

    assert save(bar, password='taken').status_code == 403
    assert save(bar, password='taken', current_password='wrong').status_code == 403

    # and it really did not change
    bar.delete('/ws/session')
    assert bar.post('/ws/session',
                    json={'name': 'sam', 'password': 'taken'}).status_code == 401
    assert bar.post('/ws/session',
                    json={'name': 'sam', 'password': 'hunter2'}).status_code == 200


def test_the_old_password_lets_it_through(bar):
    claim(bar, password='hunter2')
    assert save(bar, password='better', current_password='hunter2').status_code == 200

    bar.delete('/ws/session')
    assert bar.post('/ws/session',
                    json={'name': 'sam', 'password': 'better'}).status_code == 200


def test_an_admin_may_change_their_own_password(bar):
    """Not a guests-only path: the account holder is the account holder."""
    bar.post('/ws/session', json={'name': 'karl', 'password': 'boozemeup'})
    assert save(bar, password='new', current_password='boozemeup').status_code == 200
    bar.delete('/ws/session')
    assert bar.post('/ws/session',
                    json={'name': 'karl', 'password': 'new'}).status_code == 200


# --- what you may not do to yourself -------------------------------------------

def test_you_cannot_promote_yourself(bar):
    """The role is the whole of the authorisation model. If this endpoint took
    one, a guest would be an administrator the moment they read the docs."""
    claim(bar)
    bar.post('/ws/users/me', json={'role': 'admin'})
    assert me(bar).get_json()['role'] == 'guest'


def test_you_cannot_rename_yourself_into_somebody_else(bar):
    """The name is what every pour is filed under and what staff log in with.
    Renaming is an administrator's job on the people page."""
    claim(bar)
    bar.post('/ws/users/me', json={'name': 'karl'})
    assert me(bar).get_json()['name'] == 'sam'


# --- authenticated is not authorised -------------------------------------------

def test_a_guest_is_refused_the_settings(bar):
    """Tapping a glass logs somebody in. It must not hand them the machine.

    The screens are gated in the browser too, but that is a courtesy: this is
    the part that decides, and it has to hold whatever the menu offers.
    """
    claim(bar)
    assert bar.get('/ws/options').status_code == 403
    assert bar.post('/ws/options', json={'options': {'turbo_mode': True}}).status_code == 403


def test_a_guest_is_refused_the_people_and_the_glasses(bar):
    claim(bar)
    assert bar.get('/ws/users').status_code == 403
    assert bar.get('/ws/glasses').status_code == 403


def test_a_guest_may_still_read_the_menu_and_their_own_account(bar):
    """The line, drawn from the other side: being known is what a guest gets."""
    claim(bar)
    assert bar.get('/ws/display-options').status_code == 200
    assert bar.get('/ws/users/me').status_code == 200
