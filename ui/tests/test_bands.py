# -*- coding: utf-8 -*-
"""Wristbands: a tag that says who, and nothing about what they are drinking.

A band is a username, not a password. The number on a tag is readable by any
phone that gets near it, so on its own it identifies and proves nothing --
which is fine for a guest, who is authenticated without being authorised, and
is not fine for anybody who can change what the machine does.

Which kind of tag an unknown one is taken to be follows from the bar's two
switches and nothing else. With one kind on there is nothing to ask; with both
on, only the person holding it knows which they are holding.
"""
import pytest

from bartendro import app, db
from bartendro.model.tag import Tag
from bartendro.model.user import User, ROLE_STAFF
from bartendro.pinlock import ALLOWED, pins


@pytest.fixture
def bar(client, options):
    """A machine reading tags of both kinds, with nobody logged in."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False
    options.nfc_enabled = True
    options.nfc_glasses = True
    options.nfc_wristbands = True
    options.guests_may_add_glasses = True
    pins.passed(0)

    yield client
    app.config['LOGIN_DISABLED'] = was_disabled


def scan(bar, uid):
    res = bar.post('/ws/scan', json={'nfc_uid': uid})
    return res.status_code, res.get_json()


def claim(bar, uid, name, kind=None):
    body = {'nfc_uid': uid, 'name': name}
    if kind:
        body['kind'] = kind
    res = bar.post('/ws/glasses/claim', json=body)
    return res.status_code, res.get_json()


def staff_with_band(uid, pin='1234', name='jo'):
    hand = User(name, ROLE_STAFF, 0)
    hand.set_password('pouring')
    if pin:
        hand.set_pin(pin)
    db.session.add(hand)
    db.session.flush()
    db.session.add(Tag(uid, user_id=hand.id))
    db.session.commit()
    pins.passed(hand.id)
    return hand


# --- what an unknown tag could be --------------------------------------------

def test_with_both_kinds_on_the_screen_has_to_ask(bar):
    """Only the person holding it knows which they are holding."""
    _, body = scan(bar, 'DEADBEEF')
    assert body['status'] == 'unknown'
    assert body['kinds'] == ['glass', 'band']


def test_with_wristbands_off_it_is_a_glass(bar, options):
    options.nfc_wristbands = False
    assert scan(bar, 'DEADBEEF')[1]['kinds'] == ['glass']


def test_with_only_wristbands_on_it_is_a_band(bar, options):
    options.nfc_glasses = False
    assert scan(bar, 'DEADBEEF')[1]['kinds'] == ['band']


def test_a_machine_not_reading_tags_says_so(bar, options):
    options.nfc_enabled = False
    assert scan(bar, 'DEADBEEF')[0] == 403


# --- claiming one ------------------------------------------------------------

def test_a_band_claimed_by_a_guest_logs_them_in(bar):
    code, body = claim(bar, 'DEADBEEF', 'Sam', kind='band')

    assert code == 200
    assert body['status'] == 'person'
    assert body['person']['name'] == 'Sam'
    assert body['session']['authenticated'] is True


def test_a_claimed_band_carries_no_glass(bar):
    """It says who somebody is and nothing about what is in their hand."""
    _, body = claim(bar, 'DEADBEEF', 'Sam', kind='band')
    assert body['glass'] is None


def test_tapping_it_again_logs_them_back_in(bar):
    claim(bar, 'DEADBEEF', 'Sam', kind='band')
    bar.post('/ws/session/logout')

    _, body = scan(bar, 'DEADBEEF')
    assert body['status'] == 'person'
    assert body['session']['user'] == 'Sam'


def test_a_kind_the_bar_has_switched_off_is_not_taken(bar, options):
    """The screen sends what the bar allows; a body saying otherwise does not
    get to turn a feature on."""
    options.nfc_wristbands = False
    claim(bar, 'DEADBEEF', 'Sam', kind='band')

    assert db.session.query(Tag).one().glass_id is not None, "a glass"


def test_a_band_cannot_claim_a_staff_account(bar):
    """The rule a glass has always followed: a tag is not a way around a
    password. The PIN path is how a band becomes a way in."""
    staff_with_band('OTHERTAG')
    assert claim(bar, 'DEADBEEF', 'jo', kind='band')[0] == 409


def test_a_tag_already_a_band_is_not_also_a_glass(bar):
    claim(bar, 'DEADBEEF', 'Sam', kind='band')
    bar.post('/ws/session/logout')

    assert claim(bar, 'DEADBEEF', 'Jo', kind='glass')[0] == 409


# --- staff, and the PIN ------------------------------------------------------

def test_a_staff_band_asks_for_a_pin_rather_than_logging_in(bar):
    staff_with_band('BANDJO')

    _, body = scan(bar, 'BANDJO')
    assert body['status'] == 'needs_pin'
    assert body['person']['name'] == 'jo'
    assert body['session']['authenticated'] is False


def test_the_right_pin_finishes_it(bar):
    staff_with_band('BANDJO')
    bar.post('/ws/scan', json={'nfc_uid': 'BANDJO'})

    res = bar.post('/ws/session/band',
                   json={'nfc_uid': 'BANDJO', 'pin': '1234'})

    assert res.status_code == 200
    assert res.get_json()['session']['role'] == 'staff'


def test_the_wrong_pin_does_not(bar):
    staff_with_band('BANDJO')
    res = bar.post('/ws/session/band',
                   json={'nfc_uid': 'BANDJO', 'pin': '0000'})

    assert res.status_code == 401
    assert bar.get('/ws/session').get_json()['authenticated'] is False


def test_staff_without_a_pin_are_not_reachable_by_band(bar):
    """Owning a band must not make an account easier to get into."""
    staff_with_band('BANDJO', pin=None)
    assert scan(bar, 'BANDJO')[0] == 403


def test_guessing_gets_slower(bar):
    hand = staff_with_band('BANDJO')

    def try_pin(pin):
        return bar.post('/ws/session/band',
                        json={'nfc_uid': 'BANDJO', 'pin': pin}).status_code

    for _ in range(ALLOWED):
        assert try_pin('0000') == 401
    assert try_pin('0000') == 429

    # And the right PIN does not get through while the door is shut.
    assert try_pin('1234') == 429
    pins.passed(hand.id)


def test_a_band_nobody_has_enrolled_is_not_a_login(bar):
    res = bar.post('/ws/session/band',
                   json={'nfc_uid': 'NOSUCHTAG', 'pin': '1234'})
    assert res.status_code == 400
