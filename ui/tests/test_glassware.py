# -*- coding: utf-8 -*-
"""Shapes of glass, and where each one is.

Two things a bar already knew and the machine did not.

What shape a glass is: entering a crate of tumblers meant typing a capacity
forty times and getting one of them wrong. A type says it once, and is stamped
onto each glass as its tag is tapped -- a default, not a lookup, so an odd
glass can be corrected and re-measuring the type later leaves the shelf alone.

And why a glass is not available. One bit covered two facts -- in the
dishwasher, and broken -- and a bar counting stock needs them apart, because
one comes back tonight and the other never does.
"""
import time

import pytest

from bartendro import app, db
from bartendro.model.vessel import Vessel
from bartendro.model.pour import Pour
from bartendro.model.user import User, ROLE_STAFF


@pytest.fixture
def bar(client):
    """A member of staff, logged in, with an empty shelf."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    hand = User('jo', ROLE_STAFF, 0)
    hand.set_password('pouring')
    db.session.add(hand)
    db.session.commit()
    client.post('/ws/session', json={'name': 'jo', 'password': 'pouring'})

    yield client
    app.config['LOGIN_DISABLED'] = was_disabled


def as_staff(bar):
    """Claiming a glass logs the browser in as that guest, which is the whole
    point of it -- so staff have to come back afterwards."""
    bar.post('/ws/session', json={'name': 'jo', 'password': 'pouring'})


def add_type(bar, name, ml):
    res = bar.post('/ws/vessel-types', json={'name': name, 'capacity_ml': ml})
    assert res.status_code == 200, res.get_data(as_text=True)
    return res.get_json()['id']


def tap(bar, uid, type_id=None):
    body = {'nfc_uid': uid}
    if type_id is not None:
        body['type_id'] = type_id
    return bar.post('/ws/vessels', json=body)


def tapped(bar, uid, type_id=None):
    """The one vessel a tap made.

    The endpoint answers with a list, because one call can enter a case of six
    bottles -- so a caller that means one says so by unpacking one.
    """
    res = tap(bar, uid, type_id)
    assert res.status_code == 200, res.get_data(as_text=True)
    [made] = res.get_json()['vessels']
    return made


def scan_service(bar, uid, state):
    return bar.post('/ws/vessels/service',
                    json={'nfc_uid': uid, 'service': state})


# --- the shapes --------------------------------------------------------------

def test_a_shape_is_named_once(bar):
    add_type(bar, 'Rocks', 300)
    types = bar.get('/ws/vessel-types').get_json()['types']

    assert [(t['name'], t['capacity_ml']) for t in types] == [('Rocks', 300)]


def test_two_shapes_cannot_share_a_name(bar):
    add_type(bar, 'Rocks', 300)
    again = bar.post('/ws/vessel-types',
                     json={'name': 'Rocks', 'capacity_ml': 250})
    assert again.status_code == 409


def test_a_shape_needs_a_name(bar):
    assert bar.post('/ws/vessel-types',
                    json={'name': '  ', 'capacity_ml': 300}).status_code == 400


# --- entering a crate of them ------------------------------------------------

def test_scanning_a_crate_needs_no_typing(bar):
    """The whole point: say "rocks" once, then tap forty tags."""
    rocks = add_type(bar, 'Rocks', 300)
    for uid in ('04A224B1', '04A224B2', '04A224B3'):
        assert tap(bar, uid, rocks).status_code == 200

    shelf = bar.get('/ws/vessels?scope=glassware').get_json()['vessels']
    assert len(shelf) == 3
    assert {g['capacity_ml'] for g in shelf} == {300}
    assert {g['type_name'] for g in shelf} == {'Rocks'}


def test_an_odd_glass_can_be_corrected_afterwards(bar):
    rocks = add_type(bar, 'Rocks', 300)
    gid = tapped(bar, '04A224B1', rocks)['id']

    bar.post('/ws/vessels/%d' % gid, json={'capacity_ml': 280})
    assert db.session.get(Vessel, gid).capacity_ml == 280


def test_re_measuring_a_shape_leaves_the_shelf_alone(bar):
    """Those are physical objects somebody has already measured, and a typo
    here must not quietly resize forty of them."""
    rocks = add_type(bar, 'Rocks', 300)
    tap(bar, '04A224B1', rocks)

    bar.post('/ws/vessel-types/%d' % rocks, json={'capacity_ml': 250})

    db.session.expire_all()
    assert db.session.query(Vessel).one().capacity_ml == 300


def test_a_glass_of_no_particular_shape_is_still_a_glass(bar):
    assert tap(bar, '04A224B1').status_code == 200
    assert bar.get('/ws/vessels?scope=glassware').get_json()['vessels'][0]['type_name'] == ''


def test_a_tap_with_a_shape_that_does_not_exist_is_refused(bar):
    assert tap(bar, '04A224B1', 999).status_code == 400


def test_an_old_glass_can_be_given_a_shape_without_losing_itself(bar):
    """The reason this is an update and not a fresh row. Glasses entered
    before shapes existed have a history of pours behind them, and
    re-entering one would leave that pointing at a glass nobody has."""
    gid = tapped(bar, '04A224B1')['id']
    rocks = add_type(bar, 'Rocks', 300)

    res = bar.post('/ws/vessels/%d' % gid,
                   json={'type_id': rocks, 'capacity_ml': 300})
    assert res.status_code == 200

    db.session.expire_all()
    glass = db.session.query(Vessel).one()
    assert glass.id == gid, "the same row, so its pours still find it"
    assert glass.type_id == rocks
    assert glass.capacity_ml == 300


def test_a_shape_can_be_taken_off_a_glass_again(bar):
    rocks = add_type(bar, 'Rocks', 300)
    gid = tapped(bar, '04A224B1', rocks)['id']

    bar.post('/ws/vessels/%d' % gid, json={'type_id': 0})

    db.session.expire_all()
    assert db.session.get(Vessel, gid).type_id is None


# --- in and out of service ---------------------------------------------------

def test_a_glass_scans_into_the_sink_and_back(bar):
    rocks = add_type(bar, 'Rocks', 300)
    tap(bar, '04A224B1', rocks)

    out = scan_service(bar, '04A224B1', 'washing')
    assert out.get_json()['service'] == 'washing'
    assert scan_service(bar, '04A224B1', 'in').get_json()['service'] == 'in'


def test_a_broken_glass_can_come_back_too(bar):
    """Staff mis-scan, and a glass written off sometimes turns up."""
    tap(bar, '04A224B1')

    out = scan_service(bar, '04A224B1', 'gone')
    assert out.get_json()['service'] == 'gone'
    assert scan_service(bar, '04A224B1', 'in').get_json()['service'] == 'in'


def test_a_tag_nobody_entered_is_not_quietly_made_into_stock(bar):
    """The machine cannot tell what an unseen number is stuck to.

    A new glass, a wristband, a bottle and a travelcard in somebody's back
    pocket all arrive here identically. This used to enter one as it went, so
    one of those was quietly becoming a glass.
    """
    refused = scan_service(bar, 'DEADBEEF', 'washing')
    assert refused.status_code == 404
    assert db.session.query(Vessel).count() == 0


def test_saying_it_is_a_glass_enters_it(bar):
    """Somebody has looked at the thing. That is what `enter` is."""
    res = bar.post('/ws/vessels/service',
                   json={'nfc_uid': 'DEADBEEF', 'service': 'washing',
                         'enter': True})
    assert res.status_code == 200
    assert res.get_json()['service'] == 'washing'
    assert db.session.query(Vessel).one().nfc_uid == 'DEADBEEF'


def test_and_it_is_entered_with_the_shape_they_said(bar):
    """A glass with no capacity can never have a pour refused for being too
    big, and nothing ever comes back to measure it. If new glasses have got
    mixed in with the dirties, this is the moment to enter them properly."""
    rocks = add_type(bar, 'Rocks', 300)
    as_staff(bar)

    res = bar.post('/ws/vessels/service',
                   json={'nfc_uid': 'DEADBEEF', 'service': 'in',
                         'enter': True, 'type_id': rocks})
    assert res.status_code == 200
    assert (res.get_json()['type_name'], res.get_json()['capacity_ml']) \
        == ('Rocks', 300)


def test_a_bar_that_keeps_no_shapes_can_still_enter_one(bar):
    res = bar.post('/ws/vessels/service',
                   json={'nfc_uid': 'DEADBEEF', 'service': 'in',
                         'enter': True})
    assert res.status_code == 200
    assert res.get_json()['capacity_ml'] is None, "unmeasured, not zero"


def test_entering_a_shape_that_does_not_exist_is_refused(bar):
    res = bar.post('/ws/vessels/service',
                   json={'nfc_uid': 'DEADBEEF', 'service': 'in',
                         'enter': True, 'type_id': 999})
    assert res.status_code == 400
    assert db.session.query(Vessel).count() == 0


def test_a_wristband_says_so_rather_than_saying_it_is_unknown(bar):
    """It is not an unknown number. Offering to enter it as a glass would be
    the machine asking a question it already knows the answer to."""
    from bartendro.model.tag import Tag
    from bartendro.model.user import User, ROLE_GUEST

    who = User('sam', ROLE_GUEST, 0)
    db.session.add(who)
    db.session.flush()
    db.session.add(Tag('DEADBEEF', user_id=who.id, created_at=0))
    db.session.commit()

    for body in ({'nfc_uid': 'DEADBEEF', 'service': 'in'},
                 {'nfc_uid': 'DEADBEEF', 'service': 'in', 'enter': True}):
        refused = bar.post('/ws/vessels/service', json=body)
        assert refused.status_code == 409
        assert 'wristband' in refused.get_data(as_text=True)


def test_somewhere_a_glass_cannot_be(bar):
    tap(bar, '04A224B1')
    assert scan_service(bar, '04A224B1', 'polished').status_code == 400


def test_a_scan_with_no_tag_in_it(bar):
    assert scan_service(bar, '  ', 'washing').status_code == 400


def _pour_into(gid, *drinks):
    for when, name in drinks:
        db.session.add(Pour(time=when, drink_id=None, drink_name=name,
                            size_ml=90, vessel_id=gid))
    db.session.commit()


def test_a_glass_in_somebodys_hand_says_what_is_in_it(bar):
    """So a tray of glasses can be told apart by what is in them, which is how
    somebody clearing a table actually recognises one."""
    gid = tapped(bar, '04A224B1')['id']
    _pour_into(gid, (100, 'Old Fashioned'), (200, 'Tequila Sunrise'))
    bar.post('/ws/vessels/claim', json={'nfc_uid': '04A224B1', 'name': 'sam'})
    as_staff(bar)

    listed = {g['id']: g for g in bar.get('/ws/vessels?scope=glassware').get_json()['vessels']}
    assert listed[gid]['last_drink'] == 'Tequila Sunrise'


def test_a_glass_back_on_the_shelf_says_nothing(bar):
    """Telling a tray apart is the whole use of it, and a glass nobody is
    holding is not on a tray -- it is stock. The caption otherwise outlived
    the drinker by a week."""
    gid = tapped(bar, '04A224B1')['id']
    _pour_into(gid, (200, 'Tequila Sunrise'))
    bar.post('/ws/vessels/claim', json={'nfc_uid': '04A224B1', 'name': 'sam'})
    as_staff(bar)
    bar.delete('/ws/vessels/%d/claim' % gid)

    listed = {g['id']: g for g in bar.get('/ws/vessels?scope=glassware').get_json()['vessels']}
    assert listed[gid]['last_drink'] == ''


def test_a_glass_nothing_was_poured_into_says_nothing(bar):
    gid = tapped(bar, '04A224B1')['id']
    listed = {g['id']: g for g in bar.get('/ws/vessels?scope=glassware').get_json()['vessels']}

    assert listed[gid]['last_drink'] == ''


# --- counting the shelf ------------------------------------------------------

def test_the_shelf_is_counted_by_shape(bar):
    rocks = add_type(bar, 'Rocks', 300)
    coupe = add_type(bar, 'Coupe', 180)
    for uid in ('04A224B1', '04A224B2', '04A224B3'):
        tap(bar, uid, rocks)
    tap(bar, '04A224C1', coupe)

    scan_service(bar, '04A224B2', 'washing')
    scan_service(bar, '04A224B3', 'gone')

    listed = bar.get('/ws/vessel-types').get_json()['types']
    by_name = {t['name']: t for t in listed}
    rocks = by_name['Rocks']
    assert (rocks['on_shelf'], rocks['washing'], rocks['gone']) == (1, 1, 1)
    assert by_name['Coupe']['on_shelf'] == 1


def test_the_total_leaves_out_the_broken_ones(bar):
    """A bar counting whether it has enough is not counting those. They stay
    rows because the drinks poured into them happened."""
    rocks = add_type(bar, 'Rocks', 300)
    for uid in ('04A224B1', '04A224B2', '04A224B3'):
        tap(bar, uid, rocks)
    scan_service(bar, '04A224B2', 'washing')
    scan_service(bar, '04A224B3', 'gone')

    listed = bar.get('/ws/vessel-types').get_json()['types'][0]
    assert listed['total'] == 2, "one on the shelf and one in the sink"
    assert listed['gone'] == 1


def test_a_glass_in_a_hand_is_counted_apart_from_the_shelf(bar):
    """In circulation but not available, which is the distinction a bar
    wondering whether it has enough actually cares about."""
    rocks = add_type(bar, 'Rocks', 300)
    tap(bar, '04A224B1', rocks)
    tap(bar, '04A224B2', rocks)
    bar.post('/ws/vessels/claim', json={'nfc_uid': '04A224B1', 'name': 'Sam'})
    as_staff(bar)

    listed = bar.get('/ws/vessel-types').get_json()['types'][0]
    assert (listed['on_shelf'], listed['in_hand']) == (1, 1)
    assert listed['total'] == 2


def test_a_claim_nobody_released_is_not_a_hand(bar):
    """Otherwise the bar goes looking for glasses sitting in front of it."""
    rocks = add_type(bar, 'Rocks', 300)
    gid = tapped(bar, '04A224B1', rocks)['id']
    bar.post('/ws/vessels/claim', json={'nfc_uid': '04A224B1', 'name': 'Sam'})

    as_staff(bar)
    stale = db.session.get(Vessel, gid)
    stale.claimed_at = int(time.time()) - (13 * 3600)
    db.session.commit()

    listed = bar.get('/ws/vessel-types').get_json()['types'][0]
    assert (listed['on_shelf'], listed['in_hand']) == (1, 0)


def test_forgetting_a_shape_keeps_the_glasses(bar):
    """They are still glasses, and still the size somebody measured."""
    rocks = add_type(bar, 'Rocks', 300)
    tap(bar, '04A224B1', rocks)

    assert bar.delete('/ws/vessel-types/%d' % rocks).status_code == 200

    db.session.expire_all()
    glass = db.session.query(Vessel).one()
    assert glass.type_id is None
    assert glass.capacity_ml == 300


def test_glassware_is_not_a_guests_business(client):
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False
    try:
        assert client.get('/ws/vessel-types').status_code == 401
        assert client.post('/ws/vessels/service',
                           json={'nfc_uid': 'DEADBEEF',
                                 'service': 'gone'}).status_code == 401
    finally:
        app.config['LOGIN_DISABLED'] = was_disabled
