# -*- coding: utf-8 -*-
"""Managing the people the machine knows.

There used to be one username and one password, kept in the options table in
plain text, shared by everyone who worked the bar and changed by telling them
all the new one.
"""
import time

import pytest

from bartendro import app, db
from bartendro.model.user import User, ROLE_ADMIN, ROLE_GUEST, ROLE_STAFF


@pytest.fixture
def bar(client):
    """An admin, a staff member, and a guest known only by their glass."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    now = int(time.time())
    for name, role, password in (('karl', ROLE_ADMIN, 'boozemeup'),
                                 ('sam', ROLE_STAFF, 'pumps'),
                                 ('jo', ROLE_GUEST, None)):
        user = User(name, role, now)
        user.set_password(password)
        db.session.add(user)
    db.session.commit()

    yield client
    app.config['LOGIN_DISABLED'] = was_disabled


def login(client, name, password):
    return client.post('/ws/session', json={'name': name, 'password': password})


def as_admin(client):
    login(client, 'karl', 'boozemeup')
    return client


def users(client):
    return {u['name']: u for u in client.get('/ws/users').get_json()}


def uid(name):
    return db.session.query(User).filter_by(name=name).one().id


# --- who may look ------------------------------------------------------------

def test_the_list_is_the_administrators_business(bar):
    """Anyone who can edit it can promote themselves, so editing it and being
    an admin are the same privilege."""
    assert bar.get('/ws/users').status_code == 401

    login(bar, 'sam', 'pumps')
    assert bar.get('/ws/users').status_code == 403, "logged in, but not theirs"

    bar.delete('/ws/session')
    as_admin(bar)
    assert bar.get('/ws/users').status_code == 200


def test_a_password_never_comes_back(bar):
    everyone = users(as_admin(bar))
    assert set(everyone['karl']) == {'id', 'name', 'role', 'has_password',
                                     # Whether one is set, never what it is --
                                     # which is the whole of what a hash buys.
                                     'has_pin',
                                     'email', 'phone', 'weight_lb', 'sex',
                                     'photo', 'created_at', 'last_seen'}
    assert everyone['karl']['has_password'] is True
    assert everyone['jo']['has_password'] is False


# --- adding people -----------------------------------------------------------

def test_someone_new_can_be_added_and_can_then_log_in(bar):
    res = as_admin(bar).post('/ws/users',
                             json={'name': 'ada', 'role': 'staff', 'password': 'levers'})
    assert res.status_code == 200
    assert res.get_json()['role'] == 'staff'

    bar.delete('/ws/session')
    assert login(bar, 'ada', 'levers').status_code == 200


def test_two_people_cannot_share_a_name(bar):
    as_admin(bar)
    assert bar.post('/ws/users', json={'name': 'sam', 'role': 'guest'}).status_code == 409
    # Case does not make it a different person: they would share an evening's
    # drinking in the log.
    assert bar.post('/ws/users', json={'name': 'SAM', 'role': 'guest'}).status_code == 409


def test_staff_without_a_password_is_refused(bar):
    """The account could never be logged into, so making one is a mistake."""
    assert as_admin(bar).post('/ws/users',
                              json={'name': 'ada', 'role': 'staff'}).status_code == 400


def test_a_guest_needs_no_password(bar):
    """They are known by the glass in their hand."""
    res = as_admin(bar).post('/ws/users', json={'name': 'robin', 'role': 'guest'})
    assert res.status_code == 200
    assert res.get_json()['has_password'] is False


# --- changing people ---------------------------------------------------------

def test_only_what_was_sent_changes(bar):
    as_admin(bar)
    before = users(bar)['sam']

    res = bar.post('/ws/users/%d' % uid('sam'), json={'name': 'samantha'})
    assert res.status_code == 200

    after = users(bar)['samantha']
    assert after['role'] == before['role']
    assert after['has_password'] is True, "a name change is not a password change"


def test_a_password_can_be_replaced(bar):
    as_admin(bar)
    assert bar.post('/ws/users/%d' % uid('sam'), json={'password': 'newpumps'}).status_code == 200

    bar.delete('/ws/session')
    assert login(bar, 'sam', 'pumps').status_code == 401
    assert login(bar, 'sam', 'newpumps').status_code == 200


def test_a_blank_password_leaves_it_alone(bar):
    """The machine never sends the current one back, so a screen cannot tell an
    untouched field from an emptied one. Blank has to mean untouched."""
    as_admin(bar)
    bar.post('/ws/users/%d' % uid('sam'), json={'name': 'sam', 'password': ''})

    bar.delete('/ws/session')
    assert login(bar, 'sam', 'pumps').status_code == 200


def test_clearing_a_password_is_said_out_loud_and_only_for_guests(bar):
    as_admin(bar)
    assert bar.post('/ws/users/%d' % uid('sam'),
                    json={'clear_password': True}).status_code == 400, "sam could not log in"

    jo = uid('jo')
    bar.post('/ws/users/%d' % jo, json={'password': 'temporary'})
    assert users(bar)['jo']['has_password'] is True
    assert bar.post('/ws/users/%d' % jo, json={'clear_password': True}).status_code == 200
    assert users(bar)['jo']['has_password'] is False


# --- not locking everybody out -----------------------------------------------

def test_the_only_administrator_cannot_be_demoted(bar):
    as_admin(bar)
    assert bar.post('/ws/users/%d' % uid('karl'),
                    json={'role': 'staff'}).status_code == 400


def test_the_only_administrator_cannot_be_deleted(bar):
    as_admin(bar)
    assert bar.delete('/ws/users/%d' % uid('karl')).status_code == 400


def test_a_second_administrator_makes_both_removable(bar):
    as_admin(bar)
    bar.post('/ws/users', json={'name': 'ada', 'role': 'admin', 'password': 'levers'})
    assert bar.post('/ws/users/%d' % uid('karl'), json={'role': 'staff'}).status_code == 200


def test_you_cannot_remove_yourself(bar):
    as_admin(bar)
    bar.post('/ws/users', json={'name': 'ada', 'role': 'admin', 'password': 'levers'})
    # Not the last-admin guard: there are two now.
    assert bar.delete('/ws/users/%d' % uid('karl')).status_code == 400


def test_someone_else_can_be_removed(bar):
    as_admin(bar)
    assert bar.delete('/ws/users/%d' % uid('sam')).status_code == 200
    assert 'sam' not in users(bar)


# --- when were they last here? -------------------------------------------------
#
# The people page answers this per row, and it is the only thing that
# distinguishes an account somebody uses from one entered months ago and
# forgotten. It used to say "seen today" about both, because the constructor
# stamped last_seen with the creation time.

def test_somebody_entered_on_the_people_page_has_never_been_seen(bar):
    as_admin(bar)
    bar.post('/ws/users', json={'name': 'newbie', 'role': ROLE_STAFF,
                                'password': 'pumps'})

    row = users(bar)['newbie']
    assert row['last_seen'] == 0, (
        "an account nobody has used yet reads as seen; the people page shows "
        "that as 'seen today'")
    assert row['created_at'] > 0, "but they were certainly created"


def test_logging_in_is_what_makes_somebody_seen(bar):
    as_admin(bar)
    bar.post('/ws/users', json={'name': 'newbie', 'role': ROLE_STAFF,
                                'password': 'pumps'})
    assert users(bar)['newbie']['last_seen'] == 0
    bar.delete('/ws/session')

    login(bar, 'newbie', 'pumps')
    bar.delete('/ws/session')

    as_admin(bar)
    assert users(bar)['newbie']['last_seen'] > 0


def test_a_guest_who_taps_a_glass_has_been_seen(bar):
    """The other half, and the reason the fix is not "clear it everywhere".

    A guest row is made by claiming a glass, so for them created and seen are
    the same second -- and that is the truth, not a default nobody updated.
    """
    from time import time as now
    from bartendro.model.glass import Glass
    db.session.add(Glass('04A224B1', '7', 350, int(now())))
    db.session.commit()

    bar.delete('/ws/session')
    # Not 'Sam': the fixture already has a staff member called sam, and names
    # are matched without regard to case, so the claim would be refused.
    bar.post('/ws/glasses/claim', json={'nfc_uid': '04A224B1', 'name': 'Robin'})
    bar.delete('/ws/session')

    as_admin(bar)
    assert users(bar)['Robin']['last_seen'] > 0
