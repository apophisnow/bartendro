# -*- coding: utf-8 -*-
"""Swiping a glass, and what the machine does about it.

A tag in the base of a glass is how a guest says who they are. There is no
password in it, so a swipe both identifies somebody and logs the screen in as
them -- which is what makes the attribution a side effect of the thing they
were going to do anyway.

Nothing here touches a reader. A reader, a phone with WebNFC and this test post
the same body.
"""
import time

import pytest

from bartendro import app, db
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient
from bartendro.model.vessel import Vessel
from bartendro.model.tag import Tag
from bartendro.model.pour import Pour
from bartendro.model.user import User, ROLE_ADMIN, ROLE_STAFF
from bartendro.view.ws.vessel import CLAIM_SECONDS, normalise


@pytest.fixture
def bar(tree):
    """Three glasses off the shelf, an ingredient catalogue, and an admin."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    now = int(time.time())
    for uid, label, ml in (('04A224B1', '1', 350), ('04A224B2', '2', 350),
                           ('04A224B3', 'tall', 500)):
        db.session.add(Vessel(uid, label, ml, now))
    boss = User('karl', ROLE_ADMIN, now)
    boss.set_password('boozemeup')
    db.session.add(boss)
    db.session.commit()

    yield tree
    app.config['LOGIN_DISABLED'] = was_disabled


def scan(client, uid):
    res = client.post('/ws/scan', json={'nfc_uid': uid})
    return res.status_code, res.get_json()


def claim(client, uid, name, **rest):
    """Claim by tag, which is what the caller has: it came off the glass."""
    res = client.post('/ws/vessels/claim', json=dict(nfc_uid=uid, name=name, **rest))
    return res.status_code, res.get_json()


def uid_of(vessel_id):
    return db.session.get(Vessel, vessel_id).nfc_uid


def vessel_id(uid):
    # Through the tag, which is where a uid lives now: one number has to be
    # unique across glasses and wristbands together.
    return db.session.query(Tag).filter_by(uid=uid).one().vessel_id


def as_admin(client):
    client.post('/ws/session', json={'name': 'karl', 'password': 'boozemeup'})
    return client


# --- reading a tag -----------------------------------------------------------

def test_a_tag_nobody_entered_is_unknown(bar):
    code, body = scan(bar, 'DEADBEEF')
    assert code == 200
    assert body['status'] == 'unknown'
    assert body['vessel'] is None
    assert body['session']['authenticated'] is False


def test_a_glass_nobody_is_holding_asks_who_you_are(bar):
    _, body = scan(bar, '04A224B1')
    assert body['status'] == 'unclaimed'
    assert body['vessel']['label'] == '1'
    assert body['vessel']['capacity_ml'] == 350
    assert body['session']['authenticated'] is False, "nothing to log in as yet"


def test_readers_that_disagree_about_a_tag_find_the_same_glass(bar):
    """One reader says 04:A2:24:B1, another 04a224b1. One glass."""
    assert normalise('04:a2:24:b1') == '04A224B1'
    for spelling in ('04:A2:24:B1', '04a224b1', '04-a2-24-b1', ' 04A224B1 '):
        assert scan(bar, spelling)[1]['status'] == 'unclaimed', spelling


def test_an_empty_scan_is_refused(bar):
    assert bar.post('/ws/scan', json={'nfc_uid': '   '}).status_code == 400


# --- putting a name on it ----------------------------------------------------

def test_claiming_makes_a_guest_and_logs_them_in(bar):
    code, body = claim(bar, '04A224B1', 'Sam')
    assert code == 200
    assert body['status'] == 'claimed'
    assert body['vessel']['held_by']['name'] == 'Sam'
    assert body['vessel']['held_by']['role'] == 'guest'
    assert body['session'] == {'authenticated': True, 'user': 'Sam',
                               'user_id': body['vessel']['held_by']['id'],
                               'role': 'guest', 'photo': '',
                               # The glass they just picked up, so the menu
                               # can say a drink will not fit before pouring
                               # it. A tenth under the 350 it is entered as:
                               # what it will take rather than what it holds,
                               # since a shape is measured once and stamped
                               # onto a crate. See pour_ceiling.
                               'glass_capacity_ml': 315,
                               'setup_pending': False, 'setup_taken': False,
                               'device': '', 'device_name': '',
                               'devices_required': False,
                               'control_paired': False,
                               # Sam set no PIN, so there is nothing to prove
                               # and nothing that will ever ask.
                               'has_pin': False, 'pin_verified': False}


def test_swiping_a_claimed_glass_logs_that_person_back_in(bar):
    claim(bar, '04A224B1', 'Sam')
    bar.delete('/ws/session')

    _, body = scan(bar, '04A224B1')
    assert body['status'] == 'claimed'
    assert body['session']['user'] == 'Sam'


def test_a_returning_name_is_the_same_person_not_a_second_account(bar):
    claim(bar, '04A224B1', 'Sam')
    first = db.session.query(User).filter_by(name='Sam').one().id

    # A fresh glass next week, same name.
    claim(bar, '04A224B2', 'sam')
    assert db.session.query(User).filter_by(name='Sam').count() == 1
    assert scan(bar, '04A224B2')[1]['session']['user_id'] == first


def test_a_guest_may_set_a_pin_but_need_not(bar):
    """Almost nobody will, which is why tapping never asks for one."""
    claim(bar, '04A224B1', 'Sam')
    assert db.session.query(User).filter_by(name='Sam').one().has_pin is False

    claim(bar, '04A224B2', 'Jo', pin='1234')
    assert db.session.query(User).filter_by(name='Jo').one().has_pin is True


def test_a_claim_cannot_change_a_pin_it_did_not_ask_for(bar):
    """The hole this rule exists to close.

    Claiming is unauthenticated and keyed by a name, so without this anybody
    who knows a guest's name could take the account that guest set a PIN to
    keep.
    """
    claim(bar, '04A224B1', 'Jo', pin='1234')
    bar.delete('/ws/session')

    claim(bar, '04A224B2', 'jo', pin='9999')

    jo = db.session.query(User).filter_by(name='Jo').one()
    assert jo.check_pin('1234'), "the one they set"
    assert not jo.check_pin('9999'), "not the one somebody else typed"


def test_a_claim_cannot_edit_somebody_who_set_a_pin(bar):
    """Nor the rest of their details, by the same argument."""
    claim(bar, '04A224B1', 'Jo', pin='1234', email='jo@example.com')
    bar.delete('/ws/session')

    claim(bar, '04A224B2', 'jo', email='not-jo@example.com', weight_lb=200)

    jo = db.session.query(User).filter_by(name='Jo').one()
    assert jo.email == 'jo@example.com'
    assert jo.weight_lb == 0


def test_a_claim_cannot_edit_somebody_who_set_a_password(bar):
    """The same rule, for the other kind of secret. Staff have passwords, and
    so do guests who set one before the machine started offering PINs."""
    claim(bar, '04A224B1', 'Jo')
    db.session.query(User).filter_by(name='Jo').one().set_password('hello')
    db.session.commit()
    bar.delete('/ws/session')

    claim(bar, '04A224B2', 'jo', email='not-jo@example.com')

    assert db.session.query(User).filter_by(name='Jo').one().email == ''


def test_a_guest_with_no_secret_is_still_the_regular_coming_back(bar):
    """The rule is about credentials, not about locking returning guests out."""
    claim(bar, '04A224B1', 'Sam')
    bar.delete('/ws/session')

    claim(bar, '04A224B2', 'sam', email='sam@example.com')
    assert db.session.query(User).filter_by(name='Sam').one().email == 'sam@example.com'


def test_a_tag_is_not_a_way_around_a_staff_password(bar):
    assert claim(bar, '04A224B1', 'karl')[0] == 409


def test_a_glass_needs_a_name_on_it(bar):
    assert claim(bar, '04A224B1', '   ')[0] == 400


def test_somebody_else_can_take_the_glass(bar):
    """The welcome screen's "I'm somebody else": the glass in your hand is
    better evidence than a claim from two hours ago."""
    claim(bar, '04A224B1', 'Sam')
    _, body = claim(bar, '04A224B1', 'Jo')
    assert body['vessel']['held_by']['name'] == 'Jo'


# --- claims do not outlive the party -----------------------------------------

def test_a_claim_nobody_released_goes_stale(bar):
    """Or the first person to pick up glass 1 next week is served as Sam."""
    claim(bar, '04A224B1', 'Sam')

    held = db.session.get(Vessel, vessel_id('04A224B1'))
    held.claimed_at = int(time.time()) - CLAIM_SECONDS - 1
    db.session.commit()

    _, body = scan(bar, '04A224B1')
    assert body['status'] == 'unclaimed'
    assert body['vessel']['held_by'] is None


def test_swiping_again_keeps_a_claim_fresh(bar):
    """A glass in use all evening must not lapse in the middle of it."""
    claim(bar, '04A224B1', 'Sam')
    held = db.session.get(Vessel, vessel_id('04A224B1'))
    held.claimed_at = int(time.time()) - CLAIM_SECONDS + 60
    db.session.commit()

    scan(bar, '04A224B1')
    db.session.expire_all()
    assert int(time.time()) - db.session.get(Vessel, vessel_id('04A224B1')).claimed_at < 5


def test_a_glass_can_be_put_down(bar):
    gid = vessel_id('04A224B1')
    claim(bar, uid_of(gid), 'Sam')
    assert bar.delete('/ws/vessels/%d/claim' % gid).get_json()['status'] == 'unclaimed'
    assert scan(bar, '04A224B1')[1]['status'] == 'unclaimed'


def test_closing_time_puts_everything_back(bar):
    claim(bar, '04A224B1', 'Sam')
    claim(bar, '04A224B2', 'Jo')

    as_admin(bar)
    assert bar.post('/ws/vessels/release').status_code == 200
    assert all(g['held_by'] is None for g in bar.get('/ws/vessels?scope=glassware').get_json()['vessels'])


# --- what it is all for ------------------------------------------------------

def test_a_pour_lands_on_whoever_is_holding_the_glass(bar, options, globals_stub,
                                                      monkeypatch):
    from types import SimpleNamespace
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.ingredient import Ingredient

    options.use_liquid_level_sensors = False
    dispenser = Dispenser(db.session.get(Ingredient, 3))
    dispenser.id = 1
    dispenser.level_state = 1
    db.session.add(dispenser)
    db.session.commit()
    monkeypatch.setattr(app, 'mixer',
                        SimpleNamespace(make_drink=lambda drink, recipe, fast=False: None),
                        raising=False)

    gid = vessel_id('04A224B1')
    claim(bar, uid_of(gid), 'Sam')
    assert bar.post('/ws/drink/0/pour', json={'volumes': {'3': 44}}).status_code == 200

    pour = db.session.query(Pour).one()
    assert pour.user_id == db.session.query(User).filter_by(name='Sam').one().id
    assert pour.vessel_id == gid


def test_a_pour_nobody_claimed_belongs_to_nobody(bar, options, globals_stub,
                                                 monkeypatch):
    from types import SimpleNamespace
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.ingredient import Ingredient

    options.use_liquid_level_sensors = False
    dispenser = Dispenser(db.session.get(Ingredient, 3))
    dispenser.id = 1
    dispenser.level_state = 1
    db.session.add(dispenser)
    db.session.commit()
    monkeypatch.setattr(app, 'mixer',
                        SimpleNamespace(make_drink=lambda drink, recipe, fast=False: None),
                        raising=False)

    assert bar.post('/ws/drink/0/pour', json={'volumes': {'3': 44}}).status_code == 200
    pour = db.session.query(Pour).one()
    assert pour.user_id is None and pour.vessel_id is None


# --- entering the glasses ----------------------------------------------------

def test_glasses_are_staffs_business(bar):
    assert bar.get('/ws/vessels?scope=glassware').status_code == 401
    claim(bar, '04A224B1', 'Sam')
    assert bar.get('/ws/vessels?scope=glassware').status_code == 403, "a guest is not staff"


def test_glassware_is_staffs_business_and_not_only_admins(bar):
    """Glasses are worked during a party, not set up before one: a glass comes
    back from the dishwasher, a tag stops reading, somebody puts one down and
    walks off. The endpoints have always said staff; the screen for them sat
    under Admin, so the people handling the glasses could not reach it."""
    hand = User('jo', ROLE_STAFF, 0)
    hand.set_password('pouring')
    db.session.add(hand)
    db.session.commit()
    bar.post('/ws/session', json={'name': 'jo', 'password': 'pouring'})

    assert bar.get('/ws/vessels?scope=glassware').status_code == 200, "read the shelf"

    made = bar.post('/ws/vessels', json={'nfc_uid': '0b:12:cc:09',
                                         'label': '9', 'capacity_ml': 300})
    assert made.status_code == 200, "enter a new one"
    # A list, because one call can enter a case of six. One here.
    [entered] = made.get_json()['vessels']
    new_id = entered['id']

    assert bar.post('/ws/vessels/%d' % new_id,
                    json={'label': 'tall'}).status_code == 200, "relabel it"
    assert bar.post('/ws/vessels/release',
                    json={}).status_code == 200, "clear the shelf down"
    gone = bar.delete('/ws/vessels/%d' % new_id)
    assert gone.status_code == 200, "retire it"


def test_a_glass_can_be_entered_by_holding_it_against_a_phone(bar):
    as_admin(bar)
    res = bar.post('/ws/vessels', json={'nfc_uid': '0b:12:cc:01',
                                        'label': '4', 'capacity_ml': 400})
    assert res.status_code == 200
    [made] = res.get_json()['vessels']
    assert made['nfc_uid'] == '0B12CC01', "normalised on the way in"
    assert scan(bar, '0B12CC01')[1]['status'] == 'unclaimed'


def test_one_tag_is_one_glass(bar):
    as_admin(bar)
    assert bar.post('/ws/vessels', json={'nfc_uid': '04:a2:24:b1'}).status_code == 409


def test_a_glass_out_of_circulation_is_not_a_glass(bar):
    """Whichever way it left. Not a fourth status the welcome screen would
    have to handle: a glass in the sink is not one a guest can pick up."""
    for state in ('washing', 'gone'):
        gid = vessel_id('04A224B1')
        claim(bar, uid_of(gid), 'Sam')
        as_admin(bar)

        res = bar.post('/ws/vessels/%d' % gid, json={'service': state})
        assert res.status_code == 200, state
        assert scan(bar, '04A224B1')[1]['status'] == 'unknown', state
        assert claim(bar, uid_of(gid), 'Jo')[0] == 400, state

        bar.post('/ws/vessels/%d' % gid, json={'service': 'in'})


def test_leaving_circulation_puts_the_glass_down(bar):
    """Otherwise one dropped in the sink stays logged in as whoever had it,
    and the next tap says hello to them."""
    gid = vessel_id('04A224B1')
    claim(bar, uid_of(gid), 'Sam')
    as_admin(bar)
    bar.post('/ws/vessels/%d' % gid, json={'service': 'washing'})

    held = [g for g in bar.get('/ws/vessels?scope=glassware').get_json()['vessels'] if g['id'] == gid][0]
    assert held['held_by'] is None
    assert held['claimed_at'] == 0


# --- simulating a tap --------------------------------------------------------

def test_a_simulated_tap_goes_down_the_same_stream_a_real_one_does(bar):
    """Which is the point of it: a bench without a reader exercises the real
    path rather than a shortcut past it."""
    from bartendro import scanner

    as_admin(bar)
    listener = scanner.hub.subscribe()
    try:
        assert bar.post('/ws/scans', json={'nfc_uid': '04:a2:24:b1'}).status_code == 200
        # Staff's, never the reader's: a tap typed in or read on a phone is not
        # somebody arriving at the counter.
        assert listener.get_nowait() == ('04A224B1', 'staff')
    finally:
        scanner.hub.unsubscribe(listener)


def test_inventing_a_tap_is_staffs_business(bar):
    """Reading a tag is holding a glass against the machine. Inventing one is
    not, and an open endpoint putting arbitrary tags on every screen in the
    building is a nuisance waiting to happen."""
    assert bar.post('/ws/scans', json={'nfc_uid': '04A224B1'}).status_code == 401

    claim(bar, '04A224B1', 'Sam')
    assert bar.post('/ws/scans', json={'nfc_uid': '04A224B1'}).status_code == 403


def test_an_empty_simulated_tap_is_refused(bar):
    as_admin(bar)
    assert bar.post('/ws/scans', json={'nfc_uid': '  '}).status_code == 400


# --- a glass the machine has never seen --------------------------------------

def test_an_unknown_glass_can_be_entered_by_whoever_picked_it_up(bar):
    """The party case: pick up a glass, say who you are, start drinking. The
    alternative is finding a member of staff before you can have a drink."""
    code, body = claim(bar, '0f:ee:00:01', 'Robin')
    assert code == 200
    assert body['status'] == 'claimed'
    assert body['vessel']['nfc_uid'] == '0FEE0001'
    assert body['vessel']['held_by']['name'] == 'Robin'
    # Unlabelled and of no stated size: a guest knows neither, and the glasses
    # page is where it gets a label.
    assert body['vessel']['label'] == ''
    assert body['vessel']['capacity_ml'] is None

    assert scan(bar, '0FEE0001')[1]['status'] == 'claimed'


def test_a_bar_can_keep_its_glasses_to_itself(bar, options):
    options.guests_may_add_glasses = False

    code, _ = claim(bar, '0f:ee:00:02', 'Robin')
    assert code == 403, "somebody behind the bar has to add it"
    assert db.session.query(Tag).filter_by(uid='0FEE0002').first() is None

    # A glass that was entered is still claimable, which is the whole point of
    # the setting rather than it being a way to switch guests off.
    assert claim(bar, '04A224B1', 'Robin')[0] == 200


def test_entering_a_glass_this_way_does_not_need_a_login(bar):
    """A guest at a tablet is nobody until they claim something."""
    assert bar.get('/ws/session').get_json()['authenticated'] is False
    assert claim(bar, '0f:ee:00:03', 'Robin')[0] == 200


def test_a_claim_still_needs_a_tag(bar):
    assert bar.post('/ws/vessels/claim', json={'nfc_uid': '  ', 'name': 'Robin'}).status_code == 400


def test_deleting_a_glass_lets_go_of_what_pointed_at_it(bar):
    """A deleted glass used to leave its pours holding an id resolving to
    nothing -- seven of them on the bar machine by the time anybody looked.

    The declaration alone cannot fix it: `pour.vessel_id` is ON DELETE SET NULL
    and SQLite honours that only under PRAGMA foreign_keys ON, which this
    database does not set. So the endpoint does the clearing, and this is what
    says it still does.
    """
    assert bar.post('/ws/session',
                    json={'name': 'karl', 'password': 'boozemeup'}).status_code == 200
    gid = vessel_id('04A224B1')

    db.session.add(Pour(time=1, drink_name='Cosmopolitan', size_ml=100, vessel_id=gid))
    # A pump with the glass standing on it, which is the other thing that was
    # left holding an id after the delete.
    dispenser = Dispenser(db.session.get(Ingredient, 3))
    dispenser.vessel_id = gid
    db.session.add(dispenser)
    db.session.commit()

    assert bar.delete('/ws/vessels/%d' % gid).status_code == 200

    kept = db.session.query(Pour).filter_by(drink_name='Cosmopolitan').one()
    assert kept.vessel_id is None, "the pour stays, pointing at nothing rather than at a ghost"
    db.session.refresh(dispenser)
    assert dispenser.vessel_id is None, "the pump is empty, not holding a glass that is gone"
    assert dispenser.ingredient_id == 0, "and has forgotten what it held, not just what stood on it"
    # A tag has to point at exactly one thing -- tag_is_one_thing enforces it
    # -- so a tag whose glass is gone is not a tag any more.
    assert db.session.query(Tag).filter_by(vessel_id=gid).first() is None
    assert db.session.get(Vessel, gid) is None


def test_a_vessel_that_has_been_filled_is_not_deleted(bar):
    """`refill.vessel_id` is not nullable, so there is nowhere for those rows to
    point once the vessel is gone -- and they are the record that liquid went
    into it, priced.

    Unlike the three pointers above, this one was never silently orphaned: the
    `refills` backref nulls the child on the way out and SQLite refuses, so the
    request died as an IntegrityError and a 500. A 409 saying what to do
    instead is the whole of the change, and without the guard this test sees
    that 500.
    """
    from bartendro.model.refill import Refill

    assert bar.post('/ws/session',
                    json={'name': 'karl', 'password': 'boozemeup'}).status_code == 200
    gid = vessel_id('04A224B3')
    db.session.add(Refill(vessel_id=gid, volume_ml=750, capacity_ml=750, cost=30, at=1))
    db.session.commit()

    refused = bar.delete('/ws/vessels/%d' % gid)

    assert refused.status_code == 409
    assert 'out of use' in refused.get_json()['message']
    assert db.session.get(Vessel, gid) is not None, "still there, and still says what it poured"
    assert db.session.query(Refill).filter_by(vessel_id=gid).count() == 1


def test_nothing_dangles_after_a_glass_is_deleted(bar):
    """The check the seven rows would have failed."""
    assert bar.post('/ws/session',
                    json={'name': 'karl', 'password': 'boozemeup'}).status_code == 200
    gid = vessel_id('04A224B2')
    db.session.add(Pour(time=1, drink_name='Old Fashioned', size_ml=100, vessel_id=gid))
    db.session.commit()

    assert bar.delete('/ws/vessels/%d' % gid).status_code == 200

    dangling = db.session.execute(
        db.text("SELECT COUNT(*) FROM pour WHERE vessel_id IS NOT NULL "
                "AND vessel_id NOT IN (SELECT id FROM vessel)")).scalar()
    assert dangling == 0
