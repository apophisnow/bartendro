# -*- coding: utf-8 -*-
"""Who the machine thinks you are.

The session cookie used to *be* the credential rather than evidence of one.
`load_user` built a user out of whatever username the cookie carried and never
checked it against anything, and the key signing those cookies was a constant
in the source that every Bartendro shared -- so a password was only ever a
guard on the login form, not on the machine.
"""
import time

import pytest

from bartendro import app, db
from bartendro.model.user import User, ROLE_ADMIN, ROLE_GUEST, ROLE_STAFF


@pytest.fixture
def bar(client):
    """A machine with real login checks, and three people it knows."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    now = int(time.time())
    for name, role, password in (('karl', ROLE_ADMIN, 'boozemeup'),
                                 ('sam', ROLE_STAFF, 'pumps'),
                                 ('guest-with-a-tag', ROLE_GUEST, None)):
        user = User(name, role, now)
        user.set_password(password)
        db.session.add(user)
    db.session.commit()

    yield client
    app.config['LOGIN_DISABLED'] = was_disabled


def login(client, name, password):
    res = client.post('/ws/session', json={'name': name, 'password': password})
    return res.status_code, res.get_json()


def session(client):
    return client.get('/ws/session').get_json()


# --- the key ----------------------------------------------------------------

def test_the_signing_key_is_this_machines_own():
    key = app.config['SECRET_KEY']
    assert key != 'let our bot get you drunk!', "the constant every machine shared"
    assert len(key) >= 32


# --- logging in --------------------------------------------------------------

def test_the_right_password_gets_you_in_and_says_what_you_are(bar):
    code, body = login(bar, 'karl', 'boozemeup')
    assert code == 200
    assert body['authenticated'] is True
    assert body['user'] == 'karl'
    assert body['role'] == 'admin'
    assert body['user_id'] > 0


def test_a_wrong_password_is_refused(bar):
    assert login(bar, 'karl', 'nope')[0] == 401
    assert session(bar)['authenticated'] is False


def test_an_unknown_name_is_refused_the_same_way(bar):
    """Which of the two was wrong is not the asker's business."""
    assert login(bar, 'nobody', 'boozemeup')[0] == 401


def test_the_name_is_matched_whatever_the_caps(bar):
    assert login(bar, 'Karl', 'boozemeup')[0] == 200


def test_a_guest_with_no_password_cannot_be_logged_into(bar):
    """They are known by the glass in their hand. An account with no password
    must not be reachable by anyone who guesses the empty string."""
    assert login(bar, 'guest-with-a-tag', '')[0] == 401
    assert login(bar, 'guest-with-a-tag', 'anything')[0] == 401


def test_logging_out_leaves_nobody(bar):
    login(bar, 'karl', 'boozemeup')
    assert session(bar)['authenticated'] is True

    body = bar.delete('/ws/session').get_json()
    assert body['authenticated'] is False
    assert session(bar)['authenticated'] is False


def test_nobody_logged_in_reads_as_a_guest(bar):
    """So a screen asks one question rather than two: an anonymous browser may
    do exactly what a guest may do."""
    body = session(bar)
    assert body == {'authenticated': False, 'user': '', 'user_id': 0,
                    'role': 'guest', 'photo': '',
                    # Nobody is holding a glass, so there is no ceiling on a
                    # pour -- the same 0 an unmeasured glass reports.
                    'glass_capacity_ml': 0,
                    # This bar has an administrator with a password, so there
                    # is nothing to set up.
                    'setup_pending': False, 'setup_taken': False,
                    # No screen has been paired and the bar is not asking
                    # for one, so this browser stands where it always did.
                    'device': '', 'device_name': '',
                    'devices_required': False, 'control_paired': False,
                    # Nobody is logged in, so there is nobody to have a PIN.
                    'has_pin': False, 'pin_verified': False}


def test_a_password_is_not_stored_in_the_clear(bar):
    karl = db.session.query(User).filter_by(name='karl').one()
    assert 'boozemeup' not in (karl.password_hash or '')
    assert karl.password_hash.startswith('scrypt:')


# --- the cookie is evidence, not the credential ------------------------------

def test_a_session_naming_someone_who_is_not_there_is_nobody(bar):
    """The heart of it. A forged or stale cookie used to resolve to an
    authenticated user of whatever name it carried."""
    from bartendro.auth import load_user

    assert load_user('999999') is None
    assert load_user('not-a-number') is None
    assert load_user('karl') is None, "the session holds an id, not a name"


def test_deleting_someone_ends_their_session(bar):
    from flask import g

    login(bar, 'sam', 'pumps')
    assert session(bar)['authenticated'] is True

    db.session.delete(db.session.query(User).filter_by(name='sam').one())
    db.session.commit()

    # Flask-Login caches the user it loaded on `g`, and the test fixture holds
    # one app context open across every request where the server pushes a fresh
    # one per request. Dropping the cache is what makes this request look like
    # the next real one, rather than the same one continued.
    g.pop('_login_user', None)

    assert session(bar)['authenticated'] is False


# --- what a login is worth ---------------------------------------------------

def test_an_admin_endpoint_needs_a_login(bar):
    assert bar.get('/ws/options').status_code == 401
    login(bar, 'karl', 'boozemeup')
    assert bar.get('/ws/options').status_code == 200


def test_last_seen_is_stamped_on_the_way_in(bar):
    before = db.session.query(User).filter_by(name='karl').one().last_seen
    login(bar, 'karl', 'boozemeup')
    db.session.expire_all()
    assert db.session.query(User).filter_by(name='karl').one().last_seen >= before


# --- the cookie the whole thing rests on ---------------------------------------

def test_the_login_cookie_is_not_sent_on_another_sites_request(bar):
    """Whoever holds it is whoever it says, so where it travels is the question.

    Lax keeps it off a request some other page made -- so a page open in a
    guest's browser cannot post to the machine as the bartender logged in at
    the tablet. It is still sent when somebody follows a link here, which is
    why anything that acts on a GET is a hole this does not close.
    """
    res = bar.post('/ws/session', json={'name': 'karl', 'password': 'boozemeup'})
    assert res.status_code == 200

    cookie = res.headers.get('Set-Cookie') or ''
    assert 'session=' in cookie
    assert 'SameSite=Lax' in cookie


def test_and_javascript_cannot_read_it(bar):
    """Flask's own default, asserted because it is the other half of the rule
    and a default is a thing that can change under you."""
    res = bar.post('/ws/session', json={'name': 'karl', 'password': 'boozemeup'})
    assert 'HttpOnly' in (res.headers.get('Set-Cookie') or '')


def test_it_is_not_marked_secure_and_that_is_deliberate(bar):
    """The machine serves plain http on purpose -- see scripts/Caddyfile, which
    disables the https redirect so a guest's first sight of the bar is not a
    certificate warning. Secure would mean nobody could log in over http, which
    is the half of the machine most people reach."""
    res = bar.post('/ws/session', json={'name': 'karl', 'password': 'boozemeup'})
    assert 'Secure' not in (res.headers.get('Set-Cookie') or '')


def test_missing_board_allows_login_but_blocks_pumps(bar, monkeypatch):
    monkeypatch.setattr(app, 'startup_err', 'Cannot open I2C interface.')
    assert login(bar, 'karl', 'nope')[0] == 401
    assert login(bar, 'karl', 'boozemeup')[0] == 200
    assert session(bar)['role'] == 'admin'
    for path in ('/ws/drink/1/pour', '/ws/shots/1', '/ws/dispenser/1/on',
                 '/ws/dispenser/1/test', '/ws/clean'):
        response = bar.post(path, json={})
        assert response.status_code == 503, path
        assert response.json['message'] == app.startup_err
