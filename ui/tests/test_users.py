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
                                     'has_pin', 'awaiting_setup',
                                     'email', 'phone', 'weight_lb', 'sex',
                                     'hide_on_wall',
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


def test_staff_can_be_added_before_they_arrive(bar):
    """An administrator putting somebody on the rota should not have to invent
    a password for them and then read it out across a room."""
    res = as_admin(bar).post('/ws/users', json={'name': 'ada', 'role': 'staff'})
    assert res.status_code == 200
    assert res.get_json()['awaiting_setup'] is True


def test_a_guest_needs_no_password(bar):
    """They are known by the glass in their hand."""
    res = as_admin(bar).post('/ws/users', json={'name': 'robin', 'role': 'guest'})
    assert res.status_code == 200
    assert res.get_json()['has_password'] is False
    assert res.get_json()['awaiting_setup'] is False, \
        "a guest with no password is the ordinary case, not an unfinished one"


# --- claiming an account that was made for you --------------------------------

def unclaimed(bar, name='ada', role=ROLE_STAFF):
    as_admin(bar).post('/ws/users', json={'name': name, 'role': role})
    bar.delete('/ws/session')
    return bar


def claim(bar, name, password, pin=None):
    body = {'name': name, 'password': password}
    if pin is not None:
        body['pin'] = pin
    return bar.post('/ws/users/claim', json=body)


def test_the_first_person_to_turn_up_sets_their_own_password(bar):
    unclaimed(bar)
    assert claim(bar, 'ada', 'spanners').status_code == 200

    bar.delete('/ws/session')
    assert login(bar, 'ada', 'spanners').status_code == 200


def test_claiming_logs_them_straight_in(bar):
    """They typed a password they chose. Asking for it again immediately is
    asking somebody to prove something they did a second ago."""
    unclaimed(bar)
    assert claim(bar, 'ada', 'spanners').get_json()['role'] == 'staff'


def test_a_pin_can_be_set_at_the_same_time(bar):
    unclaimed(bar)
    assert claim(bar, 'ada', 'spanners', pin='4321').status_code == 200
    assert db.session.query(User).filter_by(name='ada').one().check_pin('4321')


def test_a_pin_is_not_required(bar):
    """It is what makes a wristband a login, and somebody who has not been
    handed one has nothing to set it for yet."""
    unclaimed(bar)
    assert claim(bar, 'ada', 'spanners').status_code == 200
    assert not db.session.query(User).filter_by(name='ada').one().has_pin


def test_an_account_can_only_be_claimed_once(bar):
    unclaimed(bar)
    claim(bar, 'ada', 'spanners')
    bar.delete('/ws/session')

    assert claim(bar, 'ada', 'something else').status_code == 403
    assert login(bar, 'ada', 'spanners').status_code == 200, "and the first one stands"


def test_an_account_that_already_has_a_password_is_not_claimable(bar):
    assert claim(bar, 'karl', 'mine now').status_code == 403
    bar.delete('/ws/session')
    assert login(bar, 'karl', 'boozemeup').status_code == 200


def test_a_staff_account_with_only_a_pin_is_not_claimable(bar):
    """A PIN is somebody having been handed a wristband, which is somebody
    having arrived. The claim is only for an account with no way in at all."""
    as_admin(bar).post('/ws/users',
                       json={'name': 'ada', 'role': 'staff', 'pin': '4321'})
    bar.delete('/ws/session')

    assert claim(bar, 'ada', 'spanners').status_code == 403


def test_a_guest_is_never_claimable(bar):
    """Every guest in the log has no password, and none of them is an
    unfinished account waiting for somebody to take it."""
    assert claim(bar, 'jo', 'hello').status_code == 403


def test_a_name_nobody_has_answers_the_same_way(bar):
    """Which of the two it was is not the asker's business, the same rule the
    login next door follows."""
    unclaimed(bar)
    nobody = claim(bar, 'nobody at all', 'hello')
    taken = claim(bar, 'jo', 'hello')

    assert nobody.status_code == taken.status_code == 403


def test_claiming_needs_a_password_to_claim_with(bar):
    unclaimed(bar)
    assert claim(bar, 'ada', '').status_code == 400
    assert db.session.query(User).filter_by(name='ada').one().awaiting_setup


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
    from bartendro.model.vessel import Vessel
    db.session.add(Vessel('04A224B1', '7', 350, int(now())))
    db.session.commit()

    bar.delete('/ws/session')
    # Not 'Sam': the fixture already has a staff member called sam, and names
    # are matched without regard to case, so the claim would be refused.
    bar.post('/ws/glasses/claim', json={'nfc_uid': '04A224B1', 'name': 'Robin'})
    bar.delete('/ws/session')

    as_admin(bar)
    assert users(bar)['Robin']['last_seen'] > 0


# --- keeping your name off the wall -------------------------------------------

def test_you_can_take_your_own_name_off_the_wall(bar):
    login(bar, 'karl', 'boozemeup')
    res = bar.post('/ws/users/me', json={'hide_on_wall': True})

    assert res.status_code == 200
    assert res.get_json()['hide_on_wall'] is True
    assert db.session.get(User, uid('karl')).hide_on_wall is True


def test_and_put_it_back(bar):
    """False has to be sayable, which is why it is a plain boolean rather than
    the blank-means-unset dance the secrets go through."""
    login(bar, 'karl', 'boozemeup')
    bar.post('/ws/users/me', json={'hide_on_wall': True})
    bar.post('/ws/users/me', json={'hide_on_wall': False})

    assert db.session.get(User, uid('karl')).hide_on_wall is False


def test_saving_something_else_leaves_it_alone(bar):
    """An absent field is left alone -- saving an email must not quietly put
    somebody back on a screen they took themselves off."""
    login(bar, 'karl', 'boozemeup')
    bar.post('/ws/users/me', json={'hide_on_wall': True})
    bar.post('/ws/users/me', json={'email': 'karl@example.com'})

    assert db.session.get(User, uid('karl')).hide_on_wall is True


def test_it_is_not_an_administrators_to_set(bar):
    """Whether somebody wants their name on a wall in the room is not a thing
    for anybody else to decide for them, so the people page cannot touch it.

    Ignored rather than refused -- UserDraft simply has no such field, and the
    people page has always dropped what it does not know. What matters is the
    flag afterwards, which is what this asserts.
    """
    as_admin(bar)
    bar.post('/ws/users/%d' % uid('jo'), json={'hide_on_wall': True})

    assert db.session.get(User, uid('jo')).hide_on_wall is False


def test_it_starts_off(bar):
    """A board of anonymous drinks is not a board. The people who want it will
    go and find it."""
    assert db.session.get(User, uid('jo')).hide_on_wall is False
