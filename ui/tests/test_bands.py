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
    res = bar.post('/ws/vessels/claim', json=body)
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
    assert body['kinds'] == ['vessel', 'band']


def test_with_wristbands_off_it_is_a_glass(bar, options):
    options.nfc_wristbands = False
    assert scan(bar, 'DEADBEEF')[1]['kinds'] == ['vessel']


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
    assert body['vessel'] is None


def test_tapping_it_again_logs_them_back_in(bar):
    claim(bar, 'DEADBEEF', 'Sam', kind='band')
    bar.delete('/ws/session')

    _, body = scan(bar, 'DEADBEEF')
    assert body['status'] == 'person'
    assert body['session']['user'] == 'Sam'


def test_a_kind_the_bar_has_switched_off_is_not_taken(bar, options):
    """The screen sends what the bar allows; a body saying otherwise does not
    get to turn a feature on."""
    options.nfc_wristbands = False
    claim(bar, 'DEADBEEF', 'Sam', kind='band')

    assert db.session.query(Tag).one().vessel_id is not None, "a glass"


def test_a_band_cannot_claim_a_staff_account(bar):
    """The rule a glass has always followed: a tag is not a way around a
    password. The PIN path is how a band becomes a way in."""
    staff_with_band('OTHERTAG')
    assert claim(bar, 'DEADBEEF', 'jo', kind='band')[0] == 409


def test_a_tag_already_a_band_is_not_also_a_glass(bar):
    claim(bar, 'DEADBEEF', 'Sam', kind='band')
    bar.delete('/ws/session')

    assert claim(bar, 'DEADBEEF', 'Jo', kind='vessel')[0] == 409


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

    res = bar.post('/ws/session/pin',
                   json={'nfc_uid': 'BANDJO', 'pin': '1234'})

    assert res.status_code == 200
    assert res.get_json()['session']['role'] == 'staff'


def test_the_wrong_pin_does_not(bar):
    staff_with_band('BANDJO')
    res = bar.post('/ws/session/pin',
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
        return bar.post('/ws/session/pin',
                        json={'nfc_uid': 'BANDJO', 'pin': pin}).status_code

    for _ in range(ALLOWED):
        assert try_pin('0000') == 401
    assert try_pin('0000') == 429

    # And the right PIN does not get through while the door is shut.
    assert try_pin('1234') == 429
    pins.passed(hand.id)


def test_a_band_nobody_has_enrolled_is_not_a_login(bar):
    res = bar.post('/ws/session/pin',
                   json={'nfc_uid': 'NOSUCHTAG', 'pin': '1234'})
    assert res.status_code == 400


# --- handing a band out, and taking it back ----------------------------------
#
# A band identifies and never authorises: it says who, the same for a guest and
# for an administrator, and what follows from being identified belongs to the
# account. A guest is simply in; staff are then asked for the PIN that proves
# the band is theirs.
#
# Staff still do not claim one the way a guest does. A guest claims by typing a
# name, and a name is not evidence -- so `_claim_band` refuses them, and a staff
# band exists only because somebody behind the bar enrolled it, which is what
# made `needs_pin` reachable at all.

def behind_the_bar(client):
    """Somebody with a staff login, which enrolling and retiring both need."""
    from bartendro.model.user import ROLE_ADMIN
    boss = User('karl', ROLE_ADMIN, 0)
    boss.set_password('boozemeup')
    db.session.add(boss)
    db.session.commit()
    client.post('/ws/session', json={'name': 'karl', 'password': 'boozemeup'})
    return client


def enrol(client, uid, user_id, pin=None):
    body = {'nfc_uid': uid, 'user_id': user_id}
    if pin is not None:
        body['pin'] = pin
    return client.post('/ws/bands', json=body)


def staff_called(name='jo', pin='1234'):
    from bartendro.model.user import ROLE_STAFF
    who = User(name, ROLE_STAFF, 0)
    who.set_password('pouring')
    if pin:
        who.set_pin(pin)
    db.session.add(who)
    db.session.commit()
    return who


def test_staff_can_put_a_band_on_somebody(bar):
    behind_the_bar(bar)
    jo = staff_called()
    assert enrol(bar, 'BANDJO', jo.id).status_code == 200

    _, body = scan(bar, 'BANDJO')
    assert body['status'] == 'needs_pin'
    assert body['person']['name'] == 'jo'


def test_a_band_is_no_use_without_a_pin_to_go_with_it(bar):
    """Said when the band is handed over rather than discovered at the reader,
    where the answer would be a refusal nobody can act on."""
    behind_the_bar(bar)
    jo = staff_called(pin=None)

    assert enrol(bar, 'BANDJO', jo.id).status_code == 400
    assert db.session.query(Tag).count() == 0, "and no band was handed over"


def test_an_admin_can_set_the_pin_while_handing_the_band_over(bar):
    """Which is the moment it is wanted. Refusing instead sends whoever is
    holding the band off to another screen to come back to this one."""
    behind_the_bar(bar)
    jo = staff_called(pin=None)

    assert enrol(bar, 'BANDJO', jo.id, pin='4321').status_code == 200

    _, body = scan(bar, 'BANDJO')
    assert body['status'] == 'needs_pin'
    assert bar.post('/ws/session/pin',
                    json={'nfc_uid': 'BANDJO', 'pin': '4321'}).status_code == 200


def test_staff_cannot_give_somebody_else_a_pin(bar):
    """A PIN is a way into an account. Handing out bands is staff's work;
    deciding who may get into what is not -- otherwise a bartender gives the
    admin account a PIN of their choosing and taps their way in as an admin."""
    behind_the_bar(bar)
    boss = staff_called(name='sam', pin=None)
    boss.role = 'admin'
    db.session.commit()
    hand = staff_called(name='jo')
    bar.post('/ws/session', json={'name': 'jo', 'password': 'pouring'})

    assert enrol(bar, 'BANDSAM', boss.id, pin='0000').status_code == 403
    assert db.session.query(Tag).count() == 0, "and no band was handed over"
    assert not db.session.get(User, boss.id).has_pin
    assert hand.id  # the enroller was who we thought


def test_a_pin_for_somebody_who_has_one_is_not_quietly_ignored(bar):
    """Somebody typed it expecting it to take. Changing one that exists is the
    people page's business, where it is not mixed up with a wristband."""
    behind_the_bar(bar)
    jo = staff_called(pin='1234')

    assert enrol(bar, 'BANDJO', jo.id, pin='9999').status_code == 400
    assert db.session.get(User, jo.id).check_pin('1234')


def test_a_guest_needs_no_pin_at_all(bar):
    """A band identifies, and a guest being identified is the whole of it."""
    behind_the_bar(bar)
    sam = User('sam', 'guest', 0)
    db.session.add(sam)
    db.session.commit()

    assert enrol(bar, 'BANDSAM', sam.id).status_code == 200
    _, body = scan(bar, 'BANDSAM')
    assert body['status'] == 'person'


def test_a_tag_already_meaning_something_is_refused(bar):
    claim(bar, 'DEADBEEF', 'Sam', kind='band')
    bar.delete('/ws/session')
    behind_the_bar(bar)
    jo = staff_called()

    assert enrol(bar, 'DEADBEEF', jo.id).status_code == 409


def test_enrolling_is_not_a_guest_thing(bar):
    jo = staff_called()
    bar.delete('/ws/session')
    assert enrol(bar, 'BANDJO', jo.id).status_code == 401


# --- retiring ----------------------------------------------------------------

def test_a_retired_band_stops_answering(bar):
    """A band cut off at the end of a night is not a way back in."""
    claim(bar, 'DEADBEEF', 'Sam', kind='band')
    tag_id = db.session.query(Tag).one().id
    bar.delete('/ws/session')
    behind_the_bar(bar)

    assert bar.delete('/ws/tags/%d' % tag_id).status_code == 200
    assert scan(bar, 'DEADBEEF')[1]['status'] == 'unknown'


def test_a_retired_tag_keeps_its_history(bar):
    """Retired rather than deleted, like everything else a pour points at."""
    claim(bar, 'DEADBEEF', 'Sam', kind='band')
    tag_id = db.session.query(Tag).one().id
    bar.delete('/ws/session')
    behind_the_bar(bar)
    bar.delete('/ws/tags/%d' % tag_id)

    assert db.session.get(Tag, tag_id) is not None
    assert db.session.query(User).filter_by(name='Sam').count() == 1


def test_a_retired_number_can_be_used_again(bar):
    """The bug this had before `tag_uid_live_undx` went partial: `tag_for`
    said the number was free while the database still held it, so the next
    use was an IntegrityError."""
    claim(bar, 'DEADBEEF', 'Sam', kind='band')
    bar.delete('/ws/session')
    behind_the_bar(bar)
    bar.delete('/ws/tags/%d' % db.session.query(Tag).one().id)
    bar.delete('/ws/session')

    assert claim(bar, 'DEADBEEF', 'Robin', kind='band')[0] == 200
    live = db.session.query(Tag).filter_by(retired=False).one()
    assert live.uid == 'DEADBEEF'
    assert db.session.query(Tag).count() == 2, "the old row is still there"


def test_the_tag_list_says_what_each_one_is(bar):
    claim(bar, 'DEADBEEF', 'Sam', kind='band')
    bar.delete('/ws/session')
    behind_the_bar(bar)

    tags = bar.get('/ws/tags').get_json()['tags']
    assert [(t['uid'], t['kind'], t['user_name']) for t in tags] == [
        ('DEADBEEF', 'band', 'Sam')]


# --- what the machine is reading with ------------------------------------------
#
# A silent reader and an absent one look identical from a bar where tags do
# nothing, and the usual cause is a name: readers are found among the input
# devices by what they call themselves, and plenty never say "NFC" at all.

def test_the_page_can_ask_what_the_reader_is(client):
    body = client.get('/ws/tags/reader').get_json()
    # A test process never starts the reader thread, which is the same answer
    # a laptop gives: nothing is being read, and the page says so rather than
    # showing switches that would do nothing.
    assert body['running'] is False
    assert body['hints'], "and says what it looked for, so a name can be fixed"


def test_it_says_what_is_plugged_in_as_well(client, monkeypatch):
    """The two disagree exactly when somebody has plugged a reader in since
    the server started, which is the case worth a sentence: nothing about it
    works until the machine is restarted."""
    monkeypatch.setattr('bartendro.scanner.attached',
                        lambda: [{'name': 'Generic NFC Reader',
                                  'path': '/dev/input/event1'}])

    body = client.get('/ws/tags/reader').get_json()

    assert body['running'] is False
    assert [d['name'] for d in body['attached']] == ['Generic NFC Reader']


def test_asking_about_the_reader_is_not_a_guest_thing(bar):
    """It names a device path, which is the machine's own business."""
    assert bar.get('/ws/tags/reader').status_code in (401, 403)
