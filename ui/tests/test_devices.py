# -*- coding: utf-8 -*-
"""Screens the bar has been introduced to.

Every browser that reaches the machine looks alike to it, which was fine while
anonymous meant "may read the menu" and wrong once it also meant "may pour" and
"may hold the stream of every tag the reader sees". Pairing is how a screen
stops being anonymous without being somebody.

Two things these tests are mostly about: that the gate is off until a bar turns
it on, and that turning it on never gets between staff and their own machine.
"""
import time

import pytest

from bartendro import app, db, pairing
from bartendro.model.device import Device, PairingCode, ROLE_DISPLAY
from bartendro.model.user import User, ROLE_ADMIN, ROLE_STAFF


@pytest.fixture
def bar(client, options):
    """A machine with an admin, a barman, and pairing switched on."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False
    pairing.codes.passed()

    options.devices_must_be_paired = True
    options.must_login_to_dispense = False

    now = int(time.time())
    for name, role, password in (('karl', ROLE_ADMIN, 'boozemeup'),
                                 ('sam', ROLE_STAFF, 'pouring')):
        who = User(name, role, now)
        who.set_password(password)
        db.session.add(who)
    db.session.commit()

    yield client

    pairing.codes.passed()
    app.config['LOGIN_DISABLED'] = was_disabled


def login(client, name='karl', password='boozemeup'):
    return client.post('/ws/session', json={'name': name, 'password': password})


def make_code(client, name='Bar tablet', role='control'):
    res = client.post('/ws/devices/code', json={'name': name, 'role': role})
    return res.status_code, res.get_json()


def pair(client, code):
    return client.post('/ws/devices/pair', json={'code': code})


def a_paired(client, role='control', name='Somewhere'):
    """A screen paired as `role`, on a browser nobody is logged into.

    The logout matters. Every test client here shares one application context,
    so flask_login's cached user outlives the client that logged it in -- and a
    staff login walks through the device gate by design, which would make these
    tests pass without proving anything.
    """
    login(client)
    _, offer = make_code(client, name, role)
    client.delete('/ws/session')

    screen = app.test_client()
    assert pair(screen, offer['code']).status_code == 200
    assert screen.get('/ws/session').get_json()['authenticated'] is False, \
        "nobody should be logged in, or the gate is not what is being tested"
    return screen


# --- off until asked for -----------------------------------------------------

def test_pairing_is_off_by_default():
    """A machine that upgrades into this goes on working exactly as it did."""
    from bartendro.options import bartendro_options
    assert bartendro_options['devices_must_be_paired'] is False


def test_an_unpaired_screen_pours_when_the_bar_is_not_asking(bar, options):
    options.devices_must_be_paired = False
    assert bar.get('/ws/dashboard').status_code == 200


def test_an_unpaired_screen_is_refused_when_it_is(bar):
    assert bar.get('/ws/dashboard').status_code == 403
    assert bar.get('/ws/scans').status_code == 403
    assert bar.post('/ws/scan', json={'nfc_uid': 'DEADBEEF'}).status_code == 403


def test_the_menu_and_the_login_stay_open(bar):
    """Or an admin could not reach the machine to pair anything with it."""
    assert bar.get('/ws/status').status_code == 200
    assert bar.get('/ws/session').status_code == 200
    assert login(bar).status_code == 200


# --- staff outrank the cookie ------------------------------------------------

def test_staff_reach_the_machine_from_any_browser(bar):
    """A password is the stronger credential. This is also what keeps a staff
    phone working as a tag reader without pairing it first."""
    login(bar, 'sam', 'pouring')
    assert bar.get('/ws/dashboard').status_code == 200
    assert bar.post('/ws/scan', json={'nfc_uid': 'DEADBEEF'}).status_code == 200


def test_a_guest_does_not(bar):
    """Being logged in is not the same as being one of the bar's screens: a
    guest is authenticated without being authorised, and the tablet they are
    standing at is the thing being asked about."""
    guest = User('jo', 'guest', int(time.time()))
    db.session.add(guest)
    db.session.commit()

    with bar.session_transaction() as sess:
        sess['_user_id'] = str(guest.id)

    assert bar.get('/ws/dashboard').status_code == 403


# --- pairing -----------------------------------------------------------------

def test_a_code_pairs_a_screen(bar):
    login(bar)
    code, offer = make_code(bar)
    assert code == 200
    assert len(offer['code']) == pairing.CODE_LENGTH

    bar.delete('/ws/session')

    screen = app.test_client()
    assert pair(screen, offer['code']).status_code == 200
    assert screen.get('/ws/session').get_json()['device'] == 'control'
    assert screen.get('/ws/dashboard').status_code == 200


def test_only_an_admin_makes_codes(bar):
    """Deciding a screen may pour is running the bar."""
    assert make_code(bar)[0] == 401

    login(bar, 'sam', 'pouring')
    assert make_code(bar)[0] == 403


def test_redeeming_is_open(bar):
    """The screen redeeming a code has no cookie and nobody logged into it,
    which is the state pairing gets it out of."""
    login(bar)
    _, offer = make_code(bar)
    bar.delete('/ws/session')

    assert pair(app.test_client(), offer['code']).status_code == 200


def test_the_typed_code_is_forgiving(bar):
    login(bar)
    _, offer = make_code(bar)
    spelled = offer['code'].lower()[:3] + '-' + offer['code'].lower()[3:]

    assert pair(app.test_client(), spelled).status_code == 200


def test_a_code_works_once(bar):
    login(bar)
    _, offer = make_code(bar)

    assert pair(app.test_client(), offer['code']).status_code == 200
    assert pair(app.test_client(), offer['code']).status_code == 400


def test_a_code_goes_stale(bar):
    login(bar)
    _, offer = make_code(bar)
    row = db.session.query(PairingCode).one()
    row.expires_at = int(time.time()) - 1
    db.session.commit()

    assert pair(app.test_client(), offer['code']).status_code == 400


def test_a_wrong_code_pairs_nothing(bar):
    login(bar)
    make_code(bar)

    assert pair(app.test_client(), 'ZZZZZZ').status_code == 400
    assert db.session.query(Device).count() == 0


def test_codes_are_not_stored_in_the_clear(bar):
    """A database taken off the machine carries no live codes."""
    login(bar)
    _, offer = make_code(bar)

    assert offer['code'] not in db.session.query(PairingCode).one().code_hash


def test_the_token_is_not_stored_in_the_clear(bar):
    login(bar)
    _, offer = make_code(bar)
    screen = app.test_client()
    pair(screen, offer['code'])

    kept = db.session.query(Device).one().token_hash
    cookie = screen.get_cookie(pairing.COOKIE)
    assert cookie is not None
    assert cookie.value not in kept


# --- what a role buys --------------------------------------------------------

def test_a_display_sees_the_dashboard(bar):
    assert a_paired(bar, ROLE_DISPLAY).get('/ws/dashboard').status_code == 200


def test_a_display_does_not_pour_or_read_tags(bar):
    """A dashboard on a wall has no business with either."""
    wall = a_paired(bar, ROLE_DISPLAY)
    assert wall.post('/ws/scan', json={'nfc_uid': 'DEADBEEF'}).status_code == 403
    assert wall.get('/ws/scans').status_code == 403


def test_a_control_screen_does(bar):
    """The other half of the pair, so the test above is about the role rather
    than about pairing failing quietly."""
    tablet = a_paired(bar, 'control')
    assert tablet.post('/ws/scan', json={'nfc_uid': 'DEADBEEF'}).status_code == 200


def test_the_screen_does_not_choose_its_own_role(bar):
    """The admin making the code settles it. A screen that could name its own
    would name the one that pours."""
    login(bar)
    _, offer = make_code(bar, 'Telly', ROLE_DISPLAY)

    screen = app.test_client()
    screen.post('/ws/devices/pair',
                json={'code': offer['code'], 'role': 'control'})
    assert db.session.query(Device).one().role == ROLE_DISPLAY


# --- revoking ----------------------------------------------------------------

def test_revoking_sends_a_screen_back_to_anonymous(bar):
    screen = a_paired(bar, 'control')
    assert screen.get('/ws/dashboard').status_code == 200

    login(bar)
    bar.delete('/ws/devices/%d' % db.session.query(Device).one().id)
    bar.delete('/ws/session')

    assert screen.get('/ws/session').get_json()['device'] == ''
    assert screen.get('/ws/dashboard').status_code == 403


def test_the_list_says_which_screen_is_asking(bar):
    """Or somebody revokes the tablet they are standing at without realising."""
    login(bar)
    _, offer = make_code(bar)
    pair(bar, offer['code'])

    devices = bar.get('/ws/devices').get_json()['devices']
    assert [d['is_this_one'] for d in devices] == [True]
    assert devices[0]['paired_by'] == 'karl'


def test_only_an_admin_lists_or_revokes(bar):
    login(bar, 'sam', 'pouring')
    assert bar.get('/ws/devices').status_code == 403
    assert bar.delete('/ws/devices/1').status_code == 403


# --- slowing down guessing ---------------------------------------------------

def test_guessing_gets_slower(bar):
    login(bar)
    make_code(bar)
    guesser = app.test_client()

    for _ in range(pairing.ALLOWED):
        assert pair(guesser, 'ZZZZZZ').status_code == 400

    assert pair(guesser, 'ZZZZZZ').status_code == 429


def test_the_wait_doubles_towards_a_ceiling():
    assert pairing.wait_after(pairing.ALLOWED) == 0
    assert pairing.wait_after(pairing.ALLOWED + 1) == pairing.FIRST_WAIT
    assert pairing.wait_after(pairing.ALLOWED + 2) == pairing.FIRST_WAIT * 2
    assert pairing.wait_after(pairing.ALLOWED + 40) == pairing.MAX_WAIT


def test_the_alphabet_leaves_out_what_people_misread():
    for confusable in 'ILOU':
        assert confusable not in pairing.ALPHABET


def test_the_session_says_which_screen_this_is(bar):
    """For staff standing in front of one of four identical tablets. The menu
    shows it in a corner rather than offering to pair a screen that already
    is -- pairing is done once, and an option that can only say so is an
    option in the way."""
    login(bar)
    _, offer = make_code(bar, name='Bar tablet')
    bar.delete('/ws/session')

    screen = app.test_client()
    pair(screen, offer['code'])

    said = screen.get('/ws/session').get_json()
    assert (said['device'], said['device_name']) == ('control', 'Bar tablet')


def test_an_unpaired_screen_has_no_name_to_show(bar):
    said = bar.get('/ws/session').get_json()
    assert said['device_name'] == ''


def test_the_session_says_whether_the_bar_has_a_control_screen(bar):
    """Which is how any screen works out whether the reader is within reach of
    it: until one is paired, every screen might be the one at the machine."""
    assert bar.get('/ws/session').get_json()['control_paired'] is False

    login(bar)
    _, offer = make_code(bar, name='Bar tablet', role='control')
    bar.delete('/ws/session')
    pair(app.test_client(), offer['code'])

    assert bar.get('/ws/session').get_json()['control_paired'] is True


def test_a_television_is_not_a_control_screen(bar):
    """Pairing the dashboard on the wall says nothing about where the reader
    is, so the question goes on being asked everywhere."""
    login(bar)
    _, offer = make_code(bar, name='The telly', role='display')
    bar.delete('/ws/session')
    pair(app.test_client(), offer['code'])

    assert bar.get('/ws/session').get_json()['control_paired'] is False


# --- iOS 12, which keeps a Lax cookie from the page's own requests ----------

IPAD_12 = ('Mozilla/5.0 (iPad; CPU OS 12_5_8 like Mac OS X) AppleWebKit/605.1.15 '
           '(KHTML, like Gecko) Version/12.1.2 Mobile/15E148 Safari/604.1')
CHROME_ON_IPAD_12 = ('Mozilla/5.0 (iPad; CPU OS 12_5_8 like Mac OS X) AppleWebKit/605.1.15 '
                     '(KHTML, like Gecko) CriOS/92.0.4515.90 Mobile/15E148 Safari/604.1')
IPAD_17 = ('Mozilla/5.0 (iPad; CPU OS 17_4 like Mac OS X) AppleWebKit/605.1.15 '
           '(KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1')
DESKTOP = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
           '(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36')


def _cookie(res, name):
    for header in res.headers.getlist('Set-Cookie'):
        if header.startswith(name + '='):
            return header
    raise AssertionError("no %s cookie in %r" % (name, res.headers.getlist('Set-Cookie')))


@pytest.mark.parametrize('agent', [IPAD_12, CHROME_ON_IPAD_12])
def test_ios_12_is_paired_with_a_cookie_it_will_send(bar, agent):
    """Found on the bar's iPad: with SameSite=Lax the address bar sent the
    cookie and every fetch the menu made went without it, so the machine
    never knew which screen the menu was on."""
    login(bar)
    _, offer = make_code(bar)
    bar.delete('/ws/session')

    res = app.test_client().post('/ws/devices/pair', json={'code': offer['code']},
                                 headers={'User-Agent': agent})
    assert res.status_code == 200
    assert 'samesite' not in _cookie(res, pairing.COOKIE).lower()


@pytest.mark.parametrize('agent', [IPAD_12, CHROME_ON_IPAD_12])
def test_ios_12_is_logged_in_with_a_cookie_it_will_send(bar, agent):
    """The same for the login, or a guest logged in by tapping a glass would
    be logged out again by the menu's next request."""
    res = bar.post('/ws/session', json={'name': 'karl', 'password': 'boozemeup'},
                   headers={'User-Agent': agent})
    assert res.status_code == 200
    assert 'samesite' not in _cookie(res, 'session').lower()


@pytest.mark.parametrize('agent', [IPAD_17, DESKTOP, ''])
def test_everybody_else_keeps_lax(bar, agent):
    res = bar.post('/ws/session', json={'name': 'karl', 'password': 'boozemeup'},
                   headers={'User-Agent': agent})
    assert 'samesite=lax' in _cookie(res, 'session').lower()

    _, offer = make_code(bar)
    bar.delete('/ws/session')
    res = app.test_client().post('/ws/devices/pair', json={'code': offer['code']},
                                 headers={'User-Agent': agent})
    assert 'samesite=lax' in _cookie(res, pairing.COOKIE).lower()
