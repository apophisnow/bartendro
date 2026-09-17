# -*- coding: utf-8 -*-
"""The vessels that stand on the pumps.

A refill has always been invisible to this machine. `level_state` is the only
notion it has of liquid being present, it is written by a sensor sweep, and the
sensors are off by default -- so nothing has ever told a stock machine that a
bottle came back.

A container is how somebody tells it, and the tag is on the vessel because the
vessel is what a person picks up. What is tested here is that one tap does the
whole act: the pump learns what is on it, the vessel learns what it holds, the
refill is written down, and the pump goes back into service.
"""
import pytest

from bartendro import app, db
from bartendro.model.glass import Glass
from bartendro.model.refill import Refill
from bartendro.model.dispenser import Dispenser
from bartendro.model.glass import Glass
from bartendro.model.ingredient import Ingredient
from bartendro.model.user import User, ROLE_STAFF


@pytest.fixture
def bar(tree, options):
    """Three stocked pumps, a member of staff at them, and tags switched on."""
    options.nfc_enabled = True
    options.nfc_glasses = True
    options.nfc_wristbands = False
    options.nfc_containers = True
    options.guests_may_add_glasses = True

    for number, ingredient_id in ((1, 3), (2, 11), (3, 4)):
        pump = Dispenser(db.session.get(Ingredient, ingredient_id))
        pump.id = number
        db.session.add(pump)

    # What the catalogue says a full bottle of Eagle Rare is, so a vessel
    # tapped onto pump 1 has somewhere to get its size from.
    eagle = db.session.get(Ingredient, 3)
    eagle.bottle_ml = 750
    eagle.bottle_cost = 30
    db.session.commit()
    return tree


def scan(bar, uid, dispenser_id=0):
    body = {'nfc_uid': uid}
    if dispenser_id:
        body['dispenser_id'] = dispenser_id
    return bar.post('/ws/containers/scan', json=body)


def vessels(bar):
    return bar.get('/ws/containers').get_json()['containers']


def pump(number):
    db.session.expire_all()
    return db.session.get(Dispenser, number)


# --- one tap, the whole act ---------------------------------------------------

def test_a_new_bottle_tapped_onto_a_pump_becomes_one(bar):
    res = scan(bar, '04A1', dispenser_id=1)
    assert res.status_code == 200, res.get_data(as_text=True)

    body = res.get_json()
    assert body['status'] == 'container'
    assert body['container']['nfc_uid'] == '04A1'
    assert body['container']['dispenser_id'] == 1
    assert pump(1).glass_id == body['container']['id']


def test_it_takes_what_the_pump_is_holding(bar):
    scan(bar, '04A1', dispenser_id=1)
    assert vessels(bar)[0]['ingredient_name'] == 'Eagle Rare'


def test_and_the_size_and_price_the_catalogue_records(bar):
    """A starting point rather than an answer, but a better one than zero."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    assert (vessel['capacity_ml'], vessel['cost']) == (750, 30)


def test_a_pump_with_no_bottle_price_starts_at_nothing(bar):
    scan(bar, '04A2', dispenser_id=2)
    [vessel] = vessels(bar)
    assert (vessel['capacity_ml'], vessel['cost']) == (0, 0)


def test_tapping_it_says_it_is_full(bar):
    scan(bar, '04A1', dispenser_id=1)
    assert vessels(bar)[0]['remaining_ml'] == 750


def test_the_pump_goes_back_into_service(bar):
    """The only thing that ever does, on a machine with the sensors off."""
    db.session.get(Dispenser, 1).level_state = 0
    db.session.commit()

    scan(bar, '04A1', dispenser_id=1)
    assert pump(1).level_state == 1


def test_a_refill_is_written_down(bar):
    scan(bar, '04A1', dispenser_id=1)

    [refill] = db.session.query(Refill).all()
    assert (refill.dispenser_id, refill.ingredient_id) == (1, 3)
    assert (refill.capacity_ml, refill.cost) == (750, 30)
    assert refill.at > 0


def test_the_refill_keeps_what_was_true_at_the_time(bar):
    """A bottle re-priced next month must not rewrite what this one cost."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.post('/ws/containers/%d' % vessel['id'], json={'cost': 45})
    scan(bar, '04A1')

    assert [r.cost for r in db.session.query(Refill).order_by(Refill.id)] \
        == [30, 45]


# --- the everyday case: the same jug comes back -------------------------------

def test_tapping_it_again_fills_it_up_where_it_stands(bar):
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    db.session.get(Glass, vessel['id']).remaining_ml = 12
    db.session.commit()

    assert scan(bar, '04A1').status_code == 200
    assert vessels(bar)[0]['remaining_ml'] == 750


def test_no_second_bottle_is_made_for_a_tag_it_knows(bar):
    scan(bar, '04A1', dispenser_id=1)
    scan(bar, '04A1')
    assert len(vessels(bar)) == 1


def test_a_bottle_on_no_pump_has_to_be_told_which(bar):
    bar.post('/ws/containers', json={'nfc_uid': '04A9', 'label': 'spare'})
    refused = scan(bar, '04A9')
    assert refused.status_code == 400
    assert 'pump' in refused.get_data(as_text=True)


def test_a_tag_nobody_has_entered_has_to_be_told_which_too(bar):
    refused = scan(bar, '04FF')
    assert refused.status_code == 400
    assert vessels(bar) == []


# --- moving a bottle ----------------------------------------------------------

def test_a_bottle_that_knows_what_it_holds_tells_the_pump(bar):
    scan(bar, '04A1', dispenser_id=1)          # Eagle Rare, from pump 1
    scan(bar, '04A1', dispenser_id=2)          # ...moved onto pump 2

    assert pump(2).ingredient_id == 3


def test_and_comes_off_the_pump_it_was_on(bar):
    scan(bar, '04A1', dispenser_id=1)
    scan(bar, '04A1', dispenser_id=2)

    assert pump(1).glass_id is None
    assert vessels(bar)[0]['dispenser_id'] == 2


def test_a_pump_holds_one_bottle_at_a_time(bar):
    scan(bar, '04A1', dispenser_id=1)
    scan(bar, '04A2', dispenser_id=1)

    on_pump = [v for v in vessels(bar) if v['dispenser_id'] == 1]
    assert [v['nfc_uid'] for v in on_pump] == ['04A2']


def test_a_pump_with_no_bottle_is_not_competing_for_the_empty_slot(bar):
    """Every pump but one has a null glass_id, and null repeats freely."""
    scan(bar, '04A1', dispenser_id=1)
    assert scan(bar, '04A2', dispenser_id=2).status_code == 200
    assert scan(bar, '04A3', dispenser_id=3).status_code == 200


# --- a number means one thing -------------------------------------------------

def test_a_glass_can_be_stood_on_a_pump(bar):
    """One table of vessels, so a mason jar is a glass when somebody drinks
    out of it and a reservoir when it is on pump 1. It used to be refused,
    which meant entering the same jar twice under two numbers -- and there is
    only one number."""
    db.session.add(Glass('04B0', 'seven', 300, 0))
    db.session.commit()

    assert scan(bar, '04B0', dispenser_id=1).status_code == 200
    assert [v['label'] for v in vessels(bar) if v['dispenser_id'] == 1] \
        == ['seven']


def test_standing_one_on_a_pump_takes_it_out_of_whoever_s_hand(bar):
    """Nobody is drinking out of a vessel with a tube in it. On a pump, in a
    hand, or on the shelf -- never two."""
    db.session.add(Glass('04B0', 'seven', 300, 0))
    db.session.commit()
    bar.post('/ws/glasses/claim', json={'nfc_uid': '04B0', 'name': 'sam'})

    scan(bar, '04B0', dispenser_id=1)

    db.session.expire_all()
    assert db.session.query(Glass).filter_by(label='seven').one().user_id is None


def test_a_bottle_cannot_be_claimed_as_a_glass(bar):
    """Without this the claim makes a second glass on the same number and
    dies on the uniqueness rule with a 500 rather than a sentence."""
    scan(bar, '04A1', dispenser_id=1)

    refused = bar.post('/ws/glasses/claim',
                       json={'nfc_uid': '04A1', 'name': 'Sam'})
    assert refused.status_code == 409
    assert 'bottle' in refused.get_data(as_text=True)


def test_a_bottle_cannot_be_entered_as_a_glass_either(bar):
    scan(bar, '04A1', dispenser_id=1)
    refused = bar.post('/ws/glasses', json={'nfc_uid': '04A1'})
    assert refused.status_code == 409


def test_tapping_one_at_the_menu_says_it_is_a_bottle(bar):
    scan(bar, '04A1', dispenser_id=1)

    body = bar.post('/ws/scan', json={'nfc_uid': '04A1'}).get_json()
    assert body['status'] == 'container'
    assert body['container']['ingredient_name'] == 'Eagle Rare'
    # Nobody has been logged in. A bottle is not a person.
    assert body['session']['authenticated'] is False


def test_a_bottle_is_a_vessel_in_the_tag_list(bar):
    """One table of vessels, so a tag on a jug is a tag on a vessel. Whether
    it is standing on a pump is a question for the dispensers."""
    scan(bar, '04A1', dispenser_id=1)
    [tag] = bar.get('/ws/tags').get_json()['tags']
    assert tag['kind'] == 'glass'
    assert tag['glass_id'] == vessels(bar)[0]['id']


# --- correcting one by hand ---------------------------------------------------

def test_correcting_the_size_does_not_claim_a_refill(bar):
    """How big the jug is and how much is in it are different facts."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.post('/ws/containers/%d' % vessel['id'], json={'capacity_ml': 1000})

    after = vessels(bar)[0]
    assert (after['capacity_ml'], after['remaining_ml']) == (1000, 750)
    assert db.session.query(Refill).count() == 1


def test_saying_what_it_holds_moves_the_pump_with_it(bar):
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.post('/ws/containers/%d' % vessel['id'], json={'ingredient_id': 11})

    assert pump(1).ingredient_id == 11


def test_a_refill_can_be_said_from_the_list_too(bar):
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    db.session.get(Glass, vessel['id']).remaining_ml = 0
    db.session.commit()

    res = bar.post('/ws/containers/%d/refill' % vessel['id'])
    assert res.status_code == 200
    assert res.get_json()['remaining_ml'] == 750
    assert db.session.query(Refill).count() == 2


# --- pouring bottles into a jug -----------------------------------------------
#
# The retail bottles are not rows anywhere. This bar puts tags on its jugs and
# not on its cartons, so what a carton is, is the ingredient's `bottle_ml` and
# `bottle_cost` -- and three of them is a multiplication the screen does before
# the machine hears about it. What arrives here is a volume and a price.

def fill(bar, vessel_id, **body):
    return bar.post('/ws/containers/%d/refill' % vessel_id, json=body)


def a_jug(bar, capacity=4000):
    """A four-litre jug on pump 1, with nothing in it yet."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.post('/ws/containers/%d' % vessel['id'],
             json={'capacity_ml': capacity})
    return vessel['id']


def test_three_cartons_into_a_jug_cost_what_three_cartons_cost(bar):
    """The case the whole thing is for. Three litres in a four-litre jug is a
    fill of 3000, and pricing it against 4000 makes every drink out of it a
    quarter too cheap."""
    jug = a_jug(bar)

    res = fill(bar, jug, volume_ml=3000, cost=7.20)
    assert res.status_code == 200

    body = res.get_json()
    assert (body['remaining_ml'], body['filled_ml']) == (3000, 3000)
    assert body['cost'] == pytest.approx(7.20)
    assert db.session.get(Glass, jug).cost_per_ml == pytest.approx(7.20 / 3000)


def test_a_fill_that_says_nothing_fills_it_to_the_top(bar):
    """A bottle put on a pump is a full bottle, which is the everyday act and
    should need no body at all."""
    jug = a_jug(bar)
    fill(bar, jug, volume_ml=3000, cost=7.20)

    body = fill(bar, jug).get_json()
    assert body['remaining_ml'] == 4000
    assert body['filled_ml'] == 4000


def test_topping_up_adds_to_what_is_in_it(bar):
    """A jug with a litre left and another carton going in holds two litres
    and is worth what both cost."""
    jug = a_jug(bar)
    fill(bar, jug, volume_ml=1000, cost=2.40)

    body = fill(bar, jug, volume_ml=1000, cost=2.40, top_up=True).get_json()
    assert body['remaining_ml'] == pytest.approx(2000)
    assert body['cost'] == pytest.approx(4.80)
    assert db.session.get(Glass, jug).cost_per_ml == pytest.approx(2.40 / 1000)


def test_topping_up_blends_two_prices(bar):
    """Cheap juice on top of dear juice is worth the sum, not either."""
    jug = a_jug(bar)
    fill(bar, jug, volume_ml=1000, cost=10.0)

    body = fill(bar, jug, volume_ml=1000, cost=2.0, top_up=True).get_json()
    assert body['cost'] == pytest.approx(12.0)
    assert db.session.get(Glass, jug).cost_per_ml == pytest.approx(12.0 / 2000)


def test_topping_up_an_empty_jug_is_just_a_fill(bar):
    """Nothing to add to, so the arithmetic has nothing to say. A refusal here
    would be a screen telling somebody the jug is too empty to fill."""
    jug = a_jug(bar)
    db.session.get(Glass, jug).remaining_ml = 0
    db.session.commit()

    body = fill(bar, jug, volume_ml=1000, cost=2.40, top_up=True).get_json()
    assert body['remaining_ml'] == pytest.approx(1000)
    assert body['cost'] == pytest.approx(2.40)


def test_topping_up_counts_what_was_already_in_it(bar):
    """Including what a bottle tapped onto the pump put there. The jug below
    starts with the 750 ml the catalogue says a bottle of Eagle Rare is."""
    jug = a_jug(bar)

    body = fill(bar, jug, volume_ml=1000, cost=2.40, top_up=True).get_json()
    assert body['remaining_ml'] == pytest.approx(1750)


def test_a_fill_can_repurpose_a_jug(bar):
    """Orange juice out, lemonade in. The vessel is the same vessel."""
    jug = a_jug(bar)

    body = fill(bar, jug, volume_ml=1000, cost=2.0, ingredient_id=11).get_json()
    assert body['ingredient_id'] == 11
    assert pump(1).ingredient_id == 3, "the pump is told separately, by a scan"


def test_a_fill_keeps_what_it_held_unless_told(bar):
    """A jug that is always orange juice should not be asked every time."""
    jug = a_jug(bar)
    before = vessels(bar)[0]['ingredient_id']

    assert fill(bar, jug, volume_ml=500,
                cost=1.0).get_json()['ingredient_id'] == before


def test_a_negative_fill_is_refused(bar):
    jug = a_jug(bar)
    assert fill(bar, jug, volume_ml=-100, cost=1).status_code == 400
    assert fill(bar, jug, volume_ml=100, cost=-1).status_code == 400


def test_the_list_says_when_each_was_last_filled(bar):
    scan(bar, '04A1', dispenser_id=1)
    assert vessels(bar)[0]['filled_at'] > 0


# --- taking one out of use ----------------------------------------------------

def test_retiring_takes_it_off_the_pump(bar):
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)

    assert bar.delete('/ws/containers/%d' % vessel['id']).status_code == 200
    assert pump(1).glass_id is None
    assert vessels(bar) == []


def test_and_lets_the_sticker_go(bar):
    """A number belongs to tags that still answer. See migration 0021."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.delete('/ws/containers/%d' % vessel['id'])

    again = scan(bar, '04A1', dispenser_id=1)
    assert again.status_code == 200
    assert len(vessels(bar)) == 1


def test_a_retired_bottle_is_not_a_bottle_at_the_reader(bar):
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.delete('/ws/containers/%d' % vessel['id'])

    assert bar.post('/ws/scan',
                    json={'nfc_uid': '04A1'}).get_json()['status'] == 'unknown'


# --- the switch ---------------------------------------------------------------

def test_a_bar_that_does_not_tag_its_bottles_is_not_offered_this(bar, options):
    options.nfc_containers = False
    assert scan(bar, '04A1', dispenser_id=1).status_code == 403


def test_nor_is_one_with_the_reader_switched_off(bar, options):
    options.nfc_enabled = False
    assert scan(bar, '04A1', dispenser_id=1).status_code == 403


def test_a_bottle_already_entered_still_reads_as_one(bar, options):
    """The switch decides whether new ones can be entered, not whether the
    machine forgets what a number already means. Saying "unknown" would invite
    a guest at the menu to enter somebody's gin as a glass."""
    scan(bar, '04A1', dispenser_id=1)
    options.nfc_containers = False

    assert bar.post('/ws/scan',
                    json={'nfc_uid': '04A1'}).get_json()['status'] == 'container'


# --- who may do it ------------------------------------------------------------

@pytest.fixture
def locked(bar):
    """The same bar with the login checks actually running.

    `conftest` sets LOGIN_DISABLED for every other test here, and `auth.py`
    short-circuits on it -- so without this fixture a test asserting that
    somebody is refused passes whatever the code does.
    """
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    hand = User('jo', ROLE_STAFF, 0)
    hand.set_password('pouring')
    db.session.add(hand)
    db.session.commit()

    yield bar
    app.config['LOGIN_DISABLED'] = was_disabled


def test_stocking_the_machine_is_staff_only(locked):
    # Proving the premise: a test client that is quietly still logged in
    # would pass this whatever the endpoint did. See test_devices.py.
    locked.delete('/ws/session')
    assert locked.get('/ws/session').get_json()['authenticated'] is False

    assert scan(locked, '04A1', dispenser_id=1).status_code in (401, 403)
    assert locked.get('/ws/containers').status_code in (401, 403)


def test_and_staff_may(locked):
    locked.post('/ws/session', json={'name': 'jo', 'password': 'pouring'})
    assert scan(locked, '04A1', dispenser_id=1).status_code == 200


# --- what the dispensers page shows ------------------------------------------

def test_the_pump_listing_says_which_bottle_is_on_it(bar):
    scan(bar, '04A1', dispenser_id=1)

    rows = {row['id']: row['container'] for row in
            bar.get('/ws/dispensers').get_json()}
    assert rows[1]['nfc_uid'] == '04A1'
    assert rows[1]['capacity_ml'] == 750
    assert rows[1]['filled_at'] > 0


def test_a_pump_with_nothing_on_it_says_so(bar):
    scan(bar, '04A1', dispenser_id=1)
    rows = {row['id']: row['container'] for row in
            bar.get('/ws/dispensers').get_json()}
    assert rows[2] is None and rows[3] is None


def test_a_bar_that_tags_nothing_is_unchanged(bar):
    """The listing every existing machine gets, and the reason the column is
    nullable: no vessels means no second query and nothing new on the wire."""
    assert [row['container'] for row in
            bar.get('/ws/dispensers').get_json()] == [None, None, None]
