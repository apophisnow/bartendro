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

from bartendro import app, db, levels
from bartendro.model.vessel import Vessel
from bartendro.model.refill import Refill
from bartendro.model.dispenser import Dispenser
from bartendro.model.vessel import Vessel
from bartendro.model.ingredient import Ingredient
from bartendro.model.user import User, ROLE_STAFF


@pytest.fixture
def bar(tree, options):
    """Three stocked pumps, a member of staff at them, and tags switched on."""
    options.nfc_enabled = True
    options.nfc_glasses = True
    options.nfc_wristbands = False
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


def scan(bar, uid, dispenser_id=0, ingredient_id=0, as_found=False):
    body = {'nfc_uid': uid}
    if dispenser_id:
        body['dispenser_id'] = dispenser_id
    if ingredient_id:
        body['ingredient_id'] = ingredient_id
    if as_found:
        body['as_found'] = True
    return bar.post('/ws/vessels/scan', json=body)


def load(bar, number, ingredient_id, **rest):
    """Put something on a pump by hand, which is what the dropdown beside each
    one does. An ingredient alone is the whole of the everyday answer."""
    return bar.post('/ws/dispenser/%d/load' % number,
                    json=dict(ingredient_id=ingredient_id, **rest))


def unload(bar, number):
    return bar.post('/ws/dispenser/%d/unload' % number)


def shelf(bar):
    return bar.get('/ws/vessels?scope=shelf').get_json()['vessels']


def unstock(number):
    """A pump nobody has said what to put on, which is how one leaves the
    factory and how the machine in the corner of a new bar starts out.

    Zero rather than null: the column is not nullable, and every reader of it
    treats a falsy value the same way.
    """
    blank = pump(number)
    blank.ingredient_id = 0
    db.session.commit()


def vessels(bar):
    return bar.get('/ws/vessels').get_json()['vessels']


def pump(number):
    db.session.expire_all()
    return db.session.get(Dispenser, number)


# --- one tap, the whole act ---------------------------------------------------

def test_a_new_bottle_tapped_onto_a_pump_becomes_one(bar):
    res = scan(bar, '04A1', dispenser_id=1)
    assert res.status_code == 200, res.get_data(as_text=True)

    body = res.get_json()
    assert body['status'] == 'bottle'
    assert body['vessel']['nfc_uid'] == '04A1'
    assert body['vessel']['dispenser_id'] == 1
    assert pump(1).vessel_id == body['vessel']['id']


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
    # Null, not 0: nobody has measured this one, and an unmeasured vessel
    # and one that holds nothing are different answers.
    assert (vessel['capacity_ml'], vessel['cost']) == (None, 0)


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
    """A bottle re-priced next month must not rewrite what this one cost. The
    rate is worked out at the moment of filling and written down, so the row
    from before the re-price keeps the old one and the row after gets the
    new."""
    scan(bar, '04A1', dispenser_id=1)

    db.session.get(Ingredient, 3).bottle_cost = 45
    db.session.commit()
    scan(bar, '04A1')

    assert [r.cost for r in db.session.query(Refill).order_by(Refill.id)] \
        == [30, 45]


# --- a pump nobody has stocked yet --------------------------------------------

def test_standing_a_new_bottle_on_an_unstocked_pump_asks_what_is_in_it(bar):
    """Neither half knows. Refused rather than recorded as a jug of nothing,
    which would leave a pump that pours nothing and a row saying so."""
    unstock(2)

    refused = scan(bar, '04A1', dispenser_id=2)
    assert refused.status_code == 400
    assert 'pump 2' in refused.get_data(as_text=True)


def test_and_nothing_is_written_on_the_way_to_refusing(bar):
    """A vessel entered and then rejected is a row somebody has to go and
    find, which is why the question is asked before anything is created."""
    unstock(2)
    scan(bar, '04A1', dispenser_id=2)

    assert db.session.query(Vessel).count() == 0


def test_saying_what_is_going_on_it_stocks_the_pump(bar):
    unstock(2)

    res = scan(bar, '04A1', dispenser_id=2, ingredient_id=3)
    assert res.status_code == 200, res.get_data(as_text=True)
    assert pump(2).ingredient_id == 3
    assert res.get_json()['vessel']['ingredient_name'] == 'Eagle Rare'


def test_a_bottle_that_knows_what_it_holds_is_not_asked(bar):
    """The vessel is what tells the pump. The question only arises when
    neither side can answer it."""
    scan(bar, '04A1', dispenser_id=1)
    unstock(2)

    assert scan(bar, '04A1', dispenser_id=2).status_code == 200
    assert pump(2).ingredient_id == 3


def test_being_told_outright_beats_what_the_bottle_last_held(bar):
    """Somebody standing at the pump has just looked at the thing in their
    hand, which is better evidence than a row written last week."""
    scan(bar, '04A1', dispenser_id=1)
    unstock(2)

    scan(bar, '04A1', dispenser_id=2, ingredient_id=11)
    assert pump(2).ingredient_id == 11
    assert vessels(bar)[0]['ingredient_id'] == 11


def test_an_ingredient_that_does_not_exist_is_refused(bar):
    unstock(2)
    assert scan(bar, '04A1', dispenser_id=2,
                ingredient_id=9999).status_code == 400


def test_filling_one_up_where_it_stands_never_asks(bar):
    """Nothing is moving and nothing is being decided: the pump already holds
    what it holds."""
    scan(bar, '04A1', dispenser_id=1)
    assert scan(bar, '04A1').status_code == 200


# --- the everyday case: the same jug comes back -------------------------------

def test_tapping_it_again_fills_it_up_where_it_stands(bar):
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    db.session.get(Vessel, vessel['id']).remaining_ml = 12
    db.session.commit()

    assert scan(bar, '04A1').status_code == 200
    assert vessels(bar)[0]['remaining_ml'] == 750


def test_no_second_bottle_is_made_for_a_tag_it_knows(bar):
    scan(bar, '04A1', dispenser_id=1)
    scan(bar, '04A1')
    assert len(vessels(bar)) == 1


def test_a_bottle_on_no_pump_has_to_be_told_which(bar):
    bar.post('/ws/vessels', json={'nfc_uid': '04A9', 'label': 'spare'})
    refused = scan(bar, '04A9')
    assert refused.status_code == 400
    assert 'pump' in refused.get_data(as_text=True)


def test_a_tag_nobody_has_entered_has_to_be_told_which_too(bar):
    refused = scan(bar, '04FF')
    assert refused.status_code == 400
    assert vessels(bar) == []


# --- off the pump for a while, and back ---------------------------------------
#
# The act that did not exist. Retiring was the only way to get a vessel off a
# pump and it means thrown away, so a jug coming off half full for an hour had
# nowhere to be. What actually happens behind a bar is that it goes on a shelf
# and comes back with the same two litres of juice in it.

def test_a_tagged_jug_comes_off_with_everything_still_in_it(bar):
    scan(bar, '04A1', dispenser_id=1)
    db.session.get(Vessel, vessels(bar)[0]['id']).remaining_ml = 300
    db.session.commit()

    unload(bar, 1)

    [put_down] = shelf(bar)
    assert put_down['remaining_ml'] == 300
    assert put_down['ingredient_id'] == 3
    assert put_down['cost'] == 30, "and what the fill cost, for the next pour"


def test_and_the_pump_it_left_is_empty(bar):
    """Not still claiming the ingredient. A pump with nothing on it pours
    nothing, and the menu losing the drink is the true answer."""
    scan(bar, '04A1', dispenser_id=1)
    unload(bar, 1)

    assert pump(1).vessel_id is None
    assert pump(1).ingredient_id == 0


def test_putting_it_back_as_it_was_keeps_what_is_in_it(bar):
    """The other half. A tap that declares a half-full jug full is how two
    litres of juice became four, and the bar finds out mid-drink."""
    scan(bar, '04A1', dispenser_id=1)
    db.session.get(Vessel, vessels(bar)[0]['id']).remaining_ml = 300
    db.session.commit()
    unload(bar, 1)

    assert scan(bar, '04A1', dispenser_id=1, as_found=True).status_code == 200

    assert vessels(bar)[0]['remaining_ml'] == 300


def test_while_an_ordinary_tap_still_says_it_is_full(bar):
    """Because that is what putting a bottle on a pump usually means, and the
    one-handed refill is the whole point of doing this by tag."""
    scan(bar, '04A1', dispenser_id=1)
    db.session.get(Vessel, vessels(bar)[0]['id']).remaining_ml = 300
    db.session.commit()
    unload(bar, 1)

    scan(bar, '04A1', dispenser_id=1)

    assert vessels(bar)[0]['remaining_ml'] == 750


def test_a_jug_put_back_nearly_empty_says_so(bar):
    """The level follows what is in it rather than being forced to OK. A jug
    that came off nearly empty going back on reading full is the same lie in a
    smaller place."""
    scan(bar, '04A1', dispenser_id=1)
    db.session.get(Vessel, vessels(bar)[0]['id']).remaining_ml = 5
    db.session.commit()
    unload(bar, 1)

    scan(bar, '04A1', dispenser_id=1, as_found=True)

    assert pump(1).level_state == levels.LEVEL_OUT


def test_as_found_means_nothing_for_a_tag_never_seen(bar):
    """There is nothing to put back. Honouring it would stand a brand-new
    bottle on a pump reading empty."""
    assert scan(bar, '04B7', dispenser_id=1, as_found=True).status_code == 200

    assert vessels(bar)[0]['remaining_ml'] == 750


def test_a_shelved_jug_still_reads_as_a_bottle_at_the_reader(bar):
    """Which is what Inspect on the dispensers page is asking.

    The reader used to ask only whether a pump pointed at it, so a jug lifted
    off pump 3 stopped being a bottle the moment it was set down -- it came
    back as an unclaimed *glass*, and swiping it at the menu offered to hand
    somebody two litres of orange juice to drink out of.
    """
    scan(bar, '04A1', dispenser_id=1)
    unload(bar, 1)

    seen = bar.post('/ws/scan', json={'nfc_uid': '04A1'}).get_json()

    assert seen['status'] == 'bottle'
    assert seen['vessel']['ingredient_id'] == 3
    assert seen['vessel']['dispenser_id'] == 0, "and says it is on no pump"


def test_an_emptied_vessel_goes_back_to_being_a_glass_at_the_reader(bar):
    """The other side of the same rule. What it holds is what decides, so a
    jug somebody has cleared is a vessel to drink out of again."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    unload(bar, 1)
    bar.post('/ws/vessels/%d' % vessel['id'], json={'ingredient_id': 0})

    seen = bar.post('/ws/scan', json={'nfc_uid': '04A1'}).get_json()

    assert seen['status'] != 'container'


def test_a_shelved_jug_can_be_stood_back_on_a_pump(bar):
    """Dragged out of the shelf and dropped on a pump, which is the same act
    as tapping it there and is how it is done on a machine with no reader."""
    scan(bar, '04A1', dispenser_id=1)
    db.session.get(Vessel, vessels(bar)[0]['id']).remaining_ml = 300
    db.session.commit()
    unload(bar, 1)
    [put_down] = shelf(bar)

    res = load(bar, 2, 0, container_id=put_down['id'])

    assert res.status_code == 200
    assert shelf(bar) == []
    assert pump(2).vessel_id == put_down['id']
    assert pump(2).ingredient_id == 3, "and the pump holds what the jug holds"


def test_and_arrives_still_holding_what_it_held(bar):
    """The point of moving it rather than tapping it: `ingredient_id` is not
    consulted and the count is not reset. The jug knows both."""
    scan(bar, '04A1', dispenser_id=1)
    db.session.get(Vessel, vessels(bar)[0]['id']).remaining_ml = 300
    db.session.commit()
    unload(bar, 1)
    [put_down] = shelf(bar)

    load(bar, 2, 11, container_id=put_down['id'])

    [moved] = vessels(bar)
    assert moved['remaining_ml'] == 300
    assert moved['ingredient_id'] == 3, "not the 11 that was sent"


def test_a_jug_can_go_straight_from_one_pump_to_another(bar):
    """Without passing through the shelf, which is what a drag does.

    Every other move test here unloads first, so the pump it is leaving is
    already clear by the time the new one claims it -- and that is the half of
    the story the bug was not in. `dispenser.vessel_id` is unique, SQLite
    checks it row by row, and both UPDATEs left the session in one
    `executemany` in whatever order the identity map held them. Where the
    claim went out first the jug was on two pumps for the length of one row
    and the machine answered 500. Moving it back the other way worked.
    """
    scan(bar, '04A1', dispenser_id=1)
    jug = vessels(bar)[0]['id']

    res = load(bar, 2, 0, container_id=jug)

    assert res.status_code == 200
    assert pump(2).vessel_id == jug
    assert pump(1).vessel_id is None, "and it is not standing on both"
    assert pump(1).ingredient_id == 0, "the pump it left holds nothing"


def test_and_back_again(bar):
    """The other direction, which is the one that used to work. The order the
    two UPDATEs go out in is not something a test can ask for, so both ways
    round are asserted rather than one and an assumption."""
    scan(bar, '04A1', dispenser_id=1)
    jug = vessels(bar)[0]['id']
    load(bar, 2, 0, container_id=jug)

    res = load(bar, 1, 0, container_id=jug)

    assert res.status_code == 200
    assert pump(1).vessel_id == jug
    assert pump(2).vessel_id is None


def test_moving_one_onto_a_stocked_pump_is_refused(bar):
    """The same rule as loading by hand. Two tagged jugs cannot stand on one
    pump, and quietly putting the other one on the shelf is a thing to find
    out about later rather than to be told."""
    scan(bar, '04A1', dispenser_id=1)
    db.session.add(Vessel('04B4', 'the other', 1000, 0))
    db.session.commit()
    scan(bar, '04B4', dispenser_id=2)
    spare = [v for v in vessels(bar) if v['nfc_uid'] == '04B4'][0]

    refused = load(bar, 1, 0, container_id=spare['id'])

    assert refused.status_code == 409


def test_and_the_bottle_it_replaces_goes_to_the_shelf(bar):
    """Even an anonymous one, which this used to retire.

    The argument for retiring was that a bottle nobody tagged has no identity
    off the pump it stood on, so there is nothing to come back for. True, and
    still not a reason for the machine to throw away three quarters of a litre
    of tequila because somebody dropped a jug on the wrong row. Nothing
    destroys a bottle on its own; somebody bins it, looking at it."""
    load(bar, 2, 11, capacity_ml=750, fill=True)
    was = pump(2).vessel_id
    scan(bar, '04A1', dispenser_id=1)
    unload(bar, 1)
    [put_down] = shelf(bar)

    load(bar, 2, 0, container_id=put_down['id'])

    assert pump(2).vessel_id == put_down['id']
    displaced = db.session.get(Vessel, was)
    assert displaced.service == 'in', "not retired"
    assert displaced.remaining_ml == 750, "and still holding what it held"
    assert was in [v['id'] for v in shelf(bar)], "and it is on the shelf"


def test_a_bottle_can_be_entered_straight_onto_the_shelf(bar):
    """Where a bottle comes from, now that it does not come from a pump. It is
    entered like anything else in this table -- a tag, a size, and what is in
    it -- and then stands on the shelf until somebody puts it on a pump.

    A tag if there is one on it, which is what makes it findable by tapping --
    and no longer what makes it enterable at all."""
    made = bar.post('/ws/vessels', json={'nfc_uid': '04NEW1', 'label': 'gin 2',
                                         'ingredient_id': 3, 'capacity_ml': 700})

    assert made.status_code == 200
    [body] = made.get_json()['vessels']
    assert body['ingredient_id'] == 3
    assert body['capacity_ml'] == 700
    assert body['dispenser_id'] == 0, "on no pump"
    assert [v['nfc_uid'] for v in shelf(bar)] == ['04NEW1']


def test_a_case_of_them_is_entered_in_one_go(bar):
    """Six bottles of the same vodka is six rows, not one row with a number.

    A row each because that is what is standing in the cupboard: two of the
    six can be half empty and one can be on pump 4, and a count cannot say
    any of that. What a count is for is the *screen*, which folds identical
    rows back together -- see `shelfGroups`."""
    made = bar.post('/ws/vessels', json={'ingredient_id': 3,
                                         'capacity_ml': 750, 'count': 6})

    assert made.status_code == 200
    assert len(made.get_json()['vessels']) == 6
    assert len(shelf(bar)) == 6
    assert {v['capacity_ml'] for v in shelf(bar)} == {750}


def test_a_case_can_be_filled_as_it_is_entered(bar):
    """A bottle somebody is carrying to the machine is a full bottle, and the
    price is stamped on in the same act. Six separate fills would be six
    round trips and a half-entered case if one of them failed."""
    bar.post('/ws/vessels', json={'ingredient_id': 3, 'capacity_ml': 750,
                                  'count': 3, 'fill': True})

    assert [v['remaining_ml'] for v in shelf(bar)] == [750, 750, 750]


def test_and_unfilled_is_still_the_default(bar):
    """An empty bottle entered on purpose is a real thing -- a jug somebody
    is about to decant into -- so the fill is asked for rather than assumed."""
    bar.post('/ws/vessels', json={'ingredient_id': 3, 'capacity_ml': 750,
                                  'count': 2})

    assert [v['remaining_ml'] for v in shelf(bar)] == [0, 0]


def test_a_tag_cannot_be_on_six_bottles(bar):
    """A tag names one bottle. The unique index would refuse the second write
    anyway, a few rows in and half done, so it is refused before any of it."""
    refused = bar.post('/ws/vessels', json={'nfc_uid': '04NEW9',
                                            'ingredient_id': 3, 'count': 4})

    assert refused.status_code == 400
    assert shelf(bar) == [], "and none of the four was entered"


def test_a_count_nobody_could_have_meant_is_refused(bar):
    """A guard on the number field, not an opinion about how much stock a bar
    keeps: 1000 in a box that wanted 10 should not make a thousand rows."""
    assert bar.post('/ws/vessels', json={'ingredient_id': 3,
                                         'count': 1000}).status_code == 422
    assert bar.post('/ws/vessels', json={'ingredient_id': 3,
                                         'count': 0}).status_code == 422


def test_and_is_not_mistaken_for_a_glass(bar):
    """The one rule that decides which page a vessel belongs to. Holding
    something puts it among the bottles whether or not it is on a pump."""
    bar.post('/ws/vessels', json={'nfc_uid': '04NEW1', 'ingredient_id': 3})

    glassware = bar.get('/ws/vessels?scope=glassware').get_json()['vessels']
    assert [v['nfc_uid'] for v in glassware] == []


def test_a_bottle_needs_no_tag_to_be_entered(bar):
    """It used to, on the argument that an untagged vessel's identity is the
    pump it stands on -- true until a bottle taken off a pump started going to
    the shelf rather than being retired. The shelf holds untagged bottles now,
    and a bar with no reader has nowhere else to enter a case of vodka."""
    made = bar.post('/ws/vessels', json={'ingredient_id': 3})

    assert made.status_code == 200
    [body] = made.get_json()['vessels']
    assert body['nfc_uid'] == ''
    assert [v['id'] for v in shelf(bar)] == [body['id']]


def test_and_the_same_is_true_when_it_is_tapped_there(bar):
    """The other way onto a pump, which has to mean the same thing.

    The two ways of doing this disagreed once already, in the other
    direction: dragging retired the bottle it displaced and tapping did not.
    Asserted from both ends so they cannot drift apart again."""
    load(bar, 2, 11, capacity_ml=750, fill=True)
    was = pump(2).vessel_id

    scan(bar, '04A1', dispenser_id=2)

    assert pump(2).vessel_id != was
    assert db.session.get(Vessel, was).service == 'in'
    assert [v['id'] for v in shelf(bar)] == [was]


def test_an_untagged_bottle_taken_off_goes_to_the_shelf(bar):
    """Like every other bottle, which is the whole of the rule now.

    It used to be retired here, and the count zeroed with it. There is still
    no way to find this one by tapping it -- nobody put a sticker on it -- but
    a bottle you have to point at on a screen is a great deal better than a
    bottle the machine has decided you no longer have."""
    load(bar, 1, 3, capacity_ml=750, fill=True)
    assert vessels(bar)[0]['capacity_ml'] == 750

    unload(bar, 1)

    assert vessels(bar) == [], "off the pumps"
    [put_down] = shelf(bar)
    assert put_down['capacity_ml'] == 750
    assert put_down['remaining_ml'] == 750, "still holding what it held"
    assert put_down['nfc_uid'] == '', "and still nothing to tap"


def test_and_can_be_stood_back_on_a_pump(bar):
    """Which is what the shelf buys. Retiring it made this impossible: the
    load refuses a retired bottle, so the only way back was to make another
    one and type its size in again."""
    load(bar, 1, 3, capacity_ml=750, fill=True)
    unload(bar, 1)
    [put_down] = shelf(bar)

    res = load(bar, 3, 0, container_id=put_down['id'])

    assert res.status_code == 200
    assert pump(3).vessel_id == put_down['id']
    assert pump(3).ingredient_id == 3


# --- moving a bottle ----------------------------------------------------------

def test_a_bottle_that_knows_what_it_holds_tells_the_pump(bar):
    scan(bar, '04A1', dispenser_id=1)          # Eagle Rare, from pump 1
    scan(bar, '04A1', dispenser_id=2)          # ...moved onto pump 2

    assert pump(2).ingredient_id == 3


def test_and_comes_off_the_pump_it_was_on(bar):
    scan(bar, '04A1', dispenser_id=1)
    scan(bar, '04A1', dispenser_id=2)

    assert pump(1).vessel_id is None
    assert vessels(bar)[0]['dispenser_id'] == 2


def test_a_pump_holds_one_bottle_at_a_time(bar):
    scan(bar, '04A1', dispenser_id=1)
    scan(bar, '04A2', dispenser_id=1)

    on_pump = [v for v in vessels(bar) if v['dispenser_id'] == 1]
    assert [v['nfc_uid'] for v in on_pump] == ['04A2']


def test_a_pump_with_no_bottle_is_not_competing_for_the_empty_slot(bar):
    """Every pump but one has a null vessel_id, and null repeats freely."""
    scan(bar, '04A1', dispenser_id=1)
    assert scan(bar, '04A2', dispenser_id=2).status_code == 200
    assert scan(bar, '04A3', dispenser_id=3).status_code == 200


# --- a number means one thing -------------------------------------------------

def test_a_glass_can_be_stood_on_a_pump(bar):
    """One table of vessels, so a mason jar is a glass when somebody drinks
    out of it and a reservoir when it is on pump 1. It used to be refused,
    which meant entering the same jar twice under two numbers -- and there is
    only one number."""
    db.session.add(Vessel('04B0', 'seven', 300, 0))
    db.session.commit()

    assert scan(bar, '04B0', dispenser_id=1).status_code == 200
    assert [v['label'] for v in vessels(bar) if v['dispenser_id'] == 1] \
        == ['seven']


def test_standing_one_on_a_pump_takes_it_out_of_whoever_s_hand(bar):
    """Nobody is drinking out of a vessel with a tube in it. On a pump, in a
    hand, or on the shelf -- never two."""
    db.session.add(Vessel('04B0', 'seven', 300, 0))
    db.session.commit()
    bar.post('/ws/vessels/claim', json={'nfc_uid': '04B0', 'name': 'sam'})

    scan(bar, '04B0', dispenser_id=1)

    db.session.expire_all()
    assert db.session.query(Vessel).filter_by(label='seven').one().user_id is None


def test_a_bottle_cannot_be_claimed_as_a_glass(bar):
    """Without this the claim makes a second glass on the same number and
    dies on the uniqueness rule with a 500 rather than a sentence."""
    scan(bar, '04A1', dispenser_id=1)

    refused = bar.post('/ws/vessels/claim',
                       json={'nfc_uid': '04A1', 'name': 'Sam'})
    assert refused.status_code == 409
    assert 'bottle' in refused.get_data(as_text=True)


def test_a_bottle_cannot_be_entered_as_a_glass_either(bar):
    scan(bar, '04A1', dispenser_id=1)
    refused = bar.post('/ws/vessels', json={'nfc_uid': '04A1'})
    assert refused.status_code == 409


def test_tapping_one_at_the_menu_says_it_is_a_bottle(bar):
    scan(bar, '04A1', dispenser_id=1)

    body = bar.post('/ws/scan', json={'nfc_uid': '04A1'}).get_json()
    assert body['status'] == 'bottle'
    assert body['vessel']['ingredient_name'] == 'Eagle Rare'
    # Nobody has been logged in. A bottle is not a person.
    assert body['session']['authenticated'] is False


def test_a_bottle_is_a_vessel_in_the_tag_list(bar):
    """One table of vessels, so a tag on a jug is a tag on a vessel. Whether
    it is standing on a pump is a question for the dispensers."""
    scan(bar, '04A1', dispenser_id=1)
    [tag] = bar.get('/ws/tags').get_json()['tags']
    assert tag['kind'] == 'vessel'
    # `glass_id` on the wire: the column is `vessel_id` now, but the API field
    # keeps its name until the schema and the routes move together.
    assert tag['vessel_id'] == vessels(bar)[0]['id']


# --- correcting one by hand ---------------------------------------------------

def test_correcting_the_size_does_not_claim_a_refill(bar):
    """How big the jug is and how much is in it are different facts."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.post('/ws/vessels/%d' % vessel['id'], json={'capacity_ml': 1000})

    after = vessels(bar)[0]
    assert (after['capacity_ml'], after['remaining_ml']) == (1000, 750)
    assert db.session.query(Refill).count() == 1


def test_saying_what_it_holds_moves_the_pump_with_it(bar):
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.post('/ws/vessels/%d' % vessel['id'], json={'ingredient_id': 11})

    assert pump(1).ingredient_id == 11


def test_a_refill_can_be_said_from_the_list_too(bar):
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    db.session.get(Vessel, vessel['id']).remaining_ml = 0
    db.session.commit()

    res = bar.post('/ws/vessels/%d/refill' % vessel['id'])
    assert res.status_code == 200
    assert res.get_json()['remaining_ml'] == 750
    assert db.session.query(Refill).count() == 2


# --- pouring bottles into a jug -----------------------------------------------
#
# The retail bottles are not rows anywhere. This bar puts tags on its jugs and
# not on its cartons, so what a carton is, is the ingredient's `bottle_ml` and
# `bottle_cost`. What arrives here is a volume and nothing else: the price is
# that rate times that volume, worked out here and stamped on.
#
# Eagle Rare is 750 ml at 30 throughout, which is 0.04 a millilitre.

def fill(bar, vessel_id, **body):
    return bar.post('/ws/vessels/%d/refill' % vessel_id, json=body)


def a_jug(bar, capacity=4000):
    """A four-litre jug on pump 1, with nothing in it yet."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.post('/ws/vessels/%d' % vessel['id'],
             json={'capacity_ml': capacity})
    return vessel['id']


def test_a_part_fill_is_priced_by_what_went_in(bar):
    """The case the whole thing is for. Three litres in a four-litre jug is a
    fill of 3000, priced against 3000 -- against 4000 makes every drink out of
    it a quarter too cheap, and against a bottle makes it wrong the other
    way."""
    jug = a_jug(bar)

    res = fill(bar, jug, volume_ml=3000)
    assert res.status_code == 200

    body = res.get_json()
    assert (body['remaining_ml'], body['filled_ml']) == (3000, 3000)
    assert body['cost'] == pytest.approx(120)
    assert db.session.get(Vessel, jug).cost_per_ml == pytest.approx(0.04)


def test_a_fill_that_says_nothing_fills_it_to_the_top(bar):
    """A bottle put on a pump is a full bottle, which is the everyday act and
    should need no body at all."""
    jug = a_jug(bar)
    fill(bar, jug, volume_ml=3000, cost=7.20)

    body = fill(bar, jug).get_json()
    assert body['remaining_ml'] == 4000
    assert body['filled_ml'] == 4000
    assert body['cost'] == pytest.approx(160)


def test_topping_up_adds_to_what_is_in_it(bar):
    """A jug with a litre left and another carton going in holds two litres
    and is worth what both cost."""
    jug = a_jug(bar)
    fill(bar, jug, volume_ml=1000)

    body = fill(bar, jug, volume_ml=1000, top_up=True).get_json()
    assert body['remaining_ml'] == pytest.approx(2000)
    assert body['cost'] == pytest.approx(80)
    assert db.session.get(Vessel, jug).cost_per_ml == pytest.approx(0.04)


def test_topping_up_blends_two_prices(bar):
    """Dear juice on top of cheap juice is worth the sum, not either -- and the
    only way the two differ now is the catalogue moving between the fills,
    which is exactly what the stamped rate is there to survive."""
    jug = a_jug(bar)
    fill(bar, jug, volume_ml=1000)

    db.session.get(Ingredient, 3).bottle_cost = 60
    db.session.commit()

    body = fill(bar, jug, volume_ml=1000, top_up=True).get_json()
    # The litre already in it keeps the 0.04 it went in at; the new one is
    # priced at today's 0.08.
    assert body['cost'] == pytest.approx(120)
    assert db.session.get(Vessel, jug).cost_per_ml == pytest.approx(0.06)


def test_topping_up_an_empty_jug_is_just_a_fill(bar):
    """Nothing to add to, so the arithmetic has nothing to say. A refusal here
    would be a screen telling somebody the jug is too empty to fill."""
    jug = a_jug(bar)
    db.session.get(Vessel, jug).remaining_ml = 0
    db.session.commit()

    body = fill(bar, jug, volume_ml=1000, top_up=True).get_json()
    assert body['remaining_ml'] == pytest.approx(1000)
    assert body['cost'] == pytest.approx(40)


def test_topping_up_counts_what_was_already_in_it(bar):
    """Including what a bottle tapped onto the pump put there. The jug below
    starts with the 750 ml the catalogue says a bottle of Eagle Rare is."""
    jug = a_jug(bar)

    body = fill(bar, jug, volume_ml=1000, top_up=True).get_json()
    assert body['remaining_ml'] == pytest.approx(1750)
    # 750 at the rate it went in at, plus a litre at today's.
    assert body['cost'] == pytest.approx(70)


def test_a_fill_can_repurpose_a_jug(bar):
    """Orange juice out, lemonade in. The vessel is the same vessel."""
    jug = a_jug(bar)

    body = fill(bar, jug, volume_ml=1000, ingredient_id=11).get_json()
    assert body['ingredient_id'] == 11
    assert pump(1).ingredient_id == 3, "the pump is told separately, by a scan"


def test_a_fill_keeps_what_it_held_unless_told(bar):
    """A jug that is always orange juice should not be asked every time."""
    jug = a_jug(bar)
    before = vessels(bar)[0]['ingredient_id']

    assert fill(bar, jug, volume_ml=500).get_json()['ingredient_id'] == before


def test_a_negative_fill_is_refused(bar):
    jug = a_jug(bar)
    assert fill(bar, jug, volume_ml=-100).status_code == 400


# --- nothing goes in past the brim -------------------------------------------
#
# A jug recorded as holding more than it holds makes every figure drawn from it
# wrong -- what is left, how full it reads, what a pour out of it costs -- and
# none of them say why.

def test_more_than_it_holds_is_refused(bar):
    jug = a_jug(bar)
    refused = fill(bar, jug, volume_ml=5000)

    assert refused.status_code == 400
    said = refused.get_data(as_text=True)
    assert '5000' in said and '4000' in said


def test_exactly_what_it_holds_is_fine(bar):
    """The brim is what the jug is for."""
    jug = a_jug(bar)
    assert fill(bar, jug, volume_ml=4000).status_code == 200


def test_topping_up_past_the_brim_is_refused(bar):
    """The jug already has the 750 a bottle of Eagle Rare put in it."""
    jug = a_jug(bar)
    refused = fill(bar, jug, volume_ml=3500, top_up=True)

    assert refused.status_code == 400
    assert '750' in refused.get_data(as_text=True), "what is already in it"


def test_topping_up_without_saying_how_much_fills_the_room_left(bar):
    """To the top, which is the capacity less what is in it -- not a capacity
    poured on top of it."""
    jug = a_jug(bar)

    body = fill(bar, jug, top_up=True).get_json()
    assert body['remaining_ml'] == pytest.approx(4000)
    assert body['filled_ml'] == pytest.approx(4000)


def test_a_vessel_nobody_measured_has_no_brim_to_pass(bar):
    """Same fallback as everything else here: no size means no ceiling."""
    db.session.add(Vessel('04B9', 'unmeasured', 0, 0))
    db.session.commit()
    [row] = [g for g in db.session.query(Vessel).all()
             if g.label == 'unmeasured']

    assert fill(bar, row.id, volume_ml=9000).status_code == 200


def test_the_list_says_when_each_was_last_filled(bar):
    scan(bar, '04A1', dispenser_id=1)
    assert vessels(bar)[0]['filled_at'] > 0


# --- taking one out of use ----------------------------------------------------

def test_retiring_takes_it_off_the_pump(bar):
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)

    assert bar.post('/ws/vessels/%d/retire' % vessel['id']).status_code == 200
    assert pump(1).vessel_id is None
    assert vessels(bar) == []


def test_and_lets_the_sticker_go(bar):
    """A number belongs to tags that still answer: `tag_uid_live_undx`.

    The ingredient has to be said again, where it used to be inherited: a
    thrown-away bottle leaves the pump holding nothing, and a pump holding
    nothing has nothing to lend the next vessel. Which is the honest answer --
    there is no vodka on pump 1 until somebody puts some there.
    """
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.post('/ws/vessels/%d/retire' % vessel['id'])

    again = scan(bar, '04A1', dispenser_id=1, ingredient_id=3)
    assert again.status_code == 200
    assert len(vessels(bar)) == 1


def test_retiring_a_bottle_empties_the_pump_it_was_on(bar):
    """The menu shrinking is the point, not a side effect. A pump whose bottle
    went in the bin has nothing to pour, and saying otherwise is how a machine
    offers a drink it cannot make."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)

    bar.post('/ws/vessels/%d/retire' % vessel['id'])

    assert pump(1).ingredient_id == 0


def test_a_retired_bottle_is_not_a_bottle_at_the_reader(bar):
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.post('/ws/vessels/%d/retire' % vessel['id'])

    assert bar.post('/ws/scan',
                    json={'nfc_uid': '04A1'}).get_json()['status'] == 'unknown'


# --- the switch ---------------------------------------------------------------

def test_a_bar_that_does_not_tag_its_glassware_is_not_offered_this(bar, options):
    """One switch, not two. A vessel on a pump is a glass with a tube in it,
    entered and shaped through the machinery the glassware page already uses,
    so asking a bar to turn on two things to get one was asking it to
    understand the table layout."""
    options.nfc_glasses = False
    assert scan(bar, '04A1', dispenser_id=1).status_code == 403


def test_nor_is_one_with_the_reader_switched_off(bar, options):
    options.nfc_enabled = False
    assert scan(bar, '04A1', dispenser_id=1).status_code == 403


def test_a_bottle_already_entered_still_reads_as_one(bar, options):
    """The switch decides whether new ones can be entered, not whether the
    machine forgets what a number already means. Saying "unknown" would invite
    a guest at the menu to enter somebody's gin as a glass."""
    scan(bar, '04A1', dispenser_id=1)
    options.nfc_glasses = False

    assert bar.post('/ws/scan',
                    json={'nfc_uid': '04A1'}).get_json()['status'] == 'bottle'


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
    assert locked.get('/ws/vessels').status_code in (401, 403)


def test_and_staff_may(locked):
    locked.post('/ws/session', json={'name': 'jo', 'password': 'pouring'})
    assert scan(locked, '04A1', dispenser_id=1).status_code == 200


def test_loading_a_pump_is_staff_work_too(locked):
    """It was admin, because it used to be a write to the dispenser row, which
    is a settings-shaped thing to be. What it actually is is somebody putting a
    bottle on a machine -- and every other control on that page, down to
    running the pump by hand, is already staff. A bartender who cannot restock
    mid-service has to go and find whoever owns the password."""
    locked.post('/ws/session', json={'name': 'jo', 'password': 'pouring'})

    assert load(locked, 1, 3).status_code == 200
    assert unload(locked, 1).status_code == 200


def test_but_not_for_somebody_who_is_not_logged_in(locked):
    # Proving the premise first: staff bypass most gates by design, so a client
    # still quietly logged in would pass this whatever the endpoint did.
    locked.delete('/ws/session')
    assert locked.get('/ws/session').get_json()['authenticated'] is False

    assert load(locked, 1, 3).status_code in (401, 403)
    assert unload(locked, 1).status_code in (401, 403)


def test_pricing_the_bottle_is_staff_work_as_well(locked):
    """The only affordance on a pump nobody has described is "New bottle", and
    it writes the catalogue -- so admin-only meant staff could stock a machine
    and never cross from the 2013 workflow into counting anything. The door
    was there and it was locked.

    What a bottle cost is not how the bar is set up. It is what is in it, and
    the person who knows is the one holding the bottle."""
    locked.post('/ws/session', json={'name': 'jo', 'password': 'pouring'})

    res = locked.post('/ws/ingredients/3/bottle',
                      json={'bottle_ml': 700, 'bottle_cost': 24})

    assert res.status_code == 200
    assert db.session.get(Ingredient, 3).bottle_cost == 24


def test_but_the_rest_of_the_catalogue_is_still_an_administrator_s(locked):
    """Only the two figures on the bottle moved. A name, an abv and where
    something sits in the tree are setting the bar up, which is why this is a
    separate address rather than a looser gate on the save next door."""
    locked.post('/ws/session', json={'name': 'jo', 'password': 'pouring'})

    refused = locked.post('/ws/ingredients/save',
                          json={'id': 3, 'name': 'Not Eagle Rare', 'abv': 1})

    assert refused.status_code in (401, 403)


def test_and_a_stranger_may_not_price_anything(locked):
    # The premise first, as above.
    locked.delete('/ws/session')
    assert locked.get('/ws/session').get_json()['authenticated'] is False

    assert locked.post('/ws/ingredients/3/bottle',
                       json={'bottle_cost': 24}).status_code in (401, 403)


# --- what the dispensers page shows ------------------------------------------

def test_the_pump_listing_says_which_bottle_is_on_it(bar):
    scan(bar, '04A1', dispenser_id=1)

    rows = {row['id']: row['vessel'] for row in
            bar.get('/ws/dispensers').get_json()}
    assert rows[1]['nfc_uid'] == '04A1'
    assert rows[1]['capacity_ml'] == 750
    assert rows[1]['filled_at'] > 0


def test_a_pump_with_nothing_on_it_says_so(bar):
    scan(bar, '04A1', dispenser_id=1)
    rows = {row['id']: row['vessel'] for row in
            bar.get('/ws/dispensers').get_json()}
    assert rows[2] is None and rows[3] is None


def test_a_bar_that_tags_nothing_is_unchanged(bar):
    """The listing every existing machine gets, and the reason the column is
    nullable: no vessels means no second query and nothing new on the wire."""
    assert [row['vessel'] for row in
            bar.get('/ws/dispensers').get_json()] == [None, None, None]


# --- which of the two pages a vessel belongs on -------------------------------
#
# One table holds the glasses and the vessels both, so each page has to say
# which half of it it means. Where the thing is standing is the whole of the
# rule: on a pump it is the bar's, and off one it is a glass.

def test_a_glass_nobody_has_stood_on_a_pump_is_not_listed_with_the_bottles(bar):
    """A bar with forty tagged tumblers should not read past them to find
    which jug has run out."""
    db.session.add(Vessel('04B0', 'seven', 300, 0))
    db.session.commit()
    scan(bar, '04A1', dispenser_id=1)

    assert [v['nfc_uid'] for v in vessels(bar)] == ['04A1']


def test_a_vessel_on_a_pump_is_not_listed_with_the_glasses(bar):
    """And the other way, or the glassware page offers to send the jug of
    orange juice to the sink while a pump is drawing from it."""
    scan(bar, '04A1', dispenser_id=1)

    assert bar.get('/ws/vessels?scope=glassware').get_json()['vessels'] == []


def test_a_jug_taken_off_its_pump_stays_with_the_bottles(bar):
    """What it holds, not where it is standing.

    This used to go the other way, on the argument that a jug nothing is
    drawing from is a vessel on a shelf. What that missed is that it is still
    full of orange juice: two litres of stock vanished from the only page that
    counts stock the moment somebody lifted it, and turned up among the
    tumblers, where nothing asks how much is in it.
    """
    scan(bar, '04A1', dispenser_id=1)
    unload(bar, 1)

    assert vessels(bar) == [], "not on a pump"
    assert [v['nfc_uid'] for v in shelf(bar)] == ['04A1'], "but still a bottle"
    assert bar.get('/ws/vessels?scope=glassware').get_json()['vessels'] == [], "and not a tumbler"


def test_an_emptied_jug_is_a_glass_again(bar):
    """The rule read from the other side. Clearing what it holds is what makes
    a mason jar a mason jar again, and it is the only thing that does."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    unload(bar, 1)
    bar.post('/ws/vessels/%d' % vessel['id'], json={'ingredient_id': 0})

    assert shelf(bar) == []
    assert [g['nfc_uid'] for g in bar.get('/ws/vessels?scope=glassware').get_json()['vessels']] == ['04A1']


def test_a_shape_used_for_both_counts_its_halves_apart(bar):
    """A mason jar is a glass when somebody drinks out of it. The glassware
    page's total is what that page can show, so the one on pump 1 is not in
    it -- otherwise the shape reads two and lists one."""
    kind = bar.post('/ws/vessel-types',
                    json={'name': 'Mason', 'capacity_ml': 1000}).get_json()
    db.session.add(Vessel('04B0', 'one', 1000, 0, type_id=kind['id']))
    db.session.add(Vessel('04B1', 'two', 1000, 0, type_id=kind['id']))
    db.session.commit()
    scan(bar, '04B1', dispenser_id=1)

    [shape] = bar.get('/ws/vessel-types').get_json()['types']
    assert (shape['on_shelf'], shape['on_pump'], shape['total']) == (1, 1, 1)


# --- a jug nobody had measured yet --------------------------------------------
#
# The bug this section is about: a jar entered on the glassware page with no
# size, stood on a pump, and given a shape afterwards. It read "0 of 828 ml,
# filled just now" over a jug somebody had just filled to the top.

def test_standing_an_unmeasured_vessel_on_a_pump_sizes_it(bar):
    """One rule for how big the thing is, wherever it came from. The tap that
    enters a new vessel takes the catalogue bottle's size; one that was already
    a glass gets the same, or the fill below puts nothing into it.

    A tap and not the dropdown, which is the distinction the whole of
    `_lend_a_size` exists for: somebody is standing at the machine with the
    bottle in their hand and the fill is part of the same gesture."""
    db.session.add(Vessel('04B0', 'the jar', 0, 0))
    db.session.commit()

    scan(bar, '04B0', dispenser_id=1)

    [vessel] = [v for v in vessels(bar) if v['label'] == 'the jar']
    assert (vessel['capacity_ml'], vessel['remaining_ml']) == (750, 750)


def test_but_putting_one_back_as_it_was_does_not_measure_it(bar):
    """The other half of the same rule, and the reason it is one decision.

    *Put back as it was* does not fill, so lending a size here would leave a
    capacity with nothing in it -- which `level_for` reads as empty, not as
    unmeasured, and the pump would come off the menu for having been tidied
    up. A vessel nobody has measured stays unmeasured, and unmeasured pours."""
    db.session.add(Vessel('04B0', 'the jar', 0, 0))
    db.session.commit()

    scan(bar, '04B0', dispenser_id=1, as_found=True)

    [vessel] = [v for v in vessels(bar) if v['label'] == 'the jar']
    assert vessel['capacity_ml'] is None
    assert pump(1).level_state == levels.LEVEL_OK, "and it still pours"


def test_and_prices_it_the_same_way(bar):
    db.session.add(Vessel('04B0', 'the jar', 0, 0))
    db.session.commit()

    scan(bar, '04B0', dispenser_id=1)

    assert vessels(bar)[0]['cost'] == 30


def test_a_vessel_that_has_a_size_keeps_it(bar):
    """Somebody measured this one. The catalogue is a fallback, not an
    opinion."""
    db.session.add(Vessel('04B0', 'the jar', 2000, 0))
    db.session.commit()

    scan(bar, '04B0', dispenser_id=1)

    [vessel] = vessels(bar)
    assert (vessel['capacity_ml'], vessel['remaining_ml']) == (2000, 2000)


# --- unmeasured is not zero ---------------------------------------------------
#
# `capacity_ml` is null for a vessel nobody has measured. It was 0, and 0 is a
# number: two halves of one endpoint pair disagreed about whether a 0 in a body
# meant "no size" or "did not say", and a fill of an unmeasured jug was written
# into the history identically to a fill of one that holds nothing.

def test_a_vessel_nobody_has_measured_says_so_rather_than_saying_zero(bar):
    load(bar, 1, 3)

    [vessel] = vessels(bar)
    assert vessel['capacity_ml'] is None


def test_and_answers_nothing_about_where_it_reads_low(bar):
    """The low figure is a fraction of the capacity, so without one there is
    no answer. This used to publish "low at 0 ml, empty at 30 ml" into every
    listing -- a confident reading about a vessel whose level is explicitly not
    tracked. `level_for` never saw it, because it bails on an unmeasured vessel
    first; the screens did."""
    load(bar, 1, 3)

    [vessel] = vessels(bar)
    assert (vessel['low_at_ml'], vessel['out_at_ml']) == (None, None)


def test_a_measured_one_still_answers_both(bar):
    load(bar, 1, 3, capacity_ml=1000, fill=True)

    [vessel] = vessels(bar)
    assert vessel['low_at_ml'] == 150, "a fifteenth of it, the house rule"
    assert vessel['out_at_ml'] == 30


def test_a_fill_records_the_size_it_could_not_measure_as_nothing(bar):
    """`refill.capacity_ml` is a snapshot of how big the vessel was at the
    moment it was filled, kept beside the volume because "filled to 3 of its 4
    litres" is a different fact from "filled 3 litres". Left NOT NULL, a fill
    of an unmeasured vessel records 0 there and the two can never be told
    apart again."""
    from bartendro.model.refill import Refill

    scan(bar, '04A1', dispenser_id=1)          # Eagle Rare, a 750 ml bottle
    measured = db.session.query(Refill).one()
    assert measured.capacity_ml == 750

    load(bar, 2, 11)                           # no catalogue bottle, no size
    [jug] = [v for v in vessels(bar) if v['dispenser_id'] == 2]
    assert jug['capacity_ml'] is None
    bar.post('/ws/vessels/%d/refill' % jug['id'], json={'volume_ml': 400})

    [unmeasured] = (db.session.query(Refill)
                    .filter(Refill.vessel_id == jug['id']).all())
    assert unmeasured.volume_ml == 400, "four hundred millilitres really went in"
    assert unmeasured.capacity_ml is None, "into a jug of unknown size"


def test_zero_on_the_way_in_still_means_unmeasured(bar):
    """What the column held before it could say so outright, and what an older
    browser sends. One spelling in the database whichever arrives."""
    load(bar, 1, 3, capacity_ml=750, fill=True)
    [vessel] = vessels(bar)
    assert vessel['capacity_ml'] == 750

    bar.post('/ws/vessels/%d' % vessel['id'], json={'capacity_ml': 0})

    assert vessels(bar)[0]['capacity_ml'] is None


def test_nothing_measurable_going_in_is_not_written_down_as_a_fill(bar):
    """A jug the machine can size neither from nor for. It goes on the pump
    and the pump goes back into service, but nothing says a fill happened --
    "filled just now" over a vessel holding an unknown amount of an unknown
    size is the sentence that started all this."""
    # Pump 2's ingredient has no catalogue bottle, so there is nothing to take
    # a size from.
    db.session.add(Vessel('04B0', 'the jar', 0, 0))
    db.session.commit()

    assert scan(bar, '04B0', dispenser_id=2).status_code == 200

    assert db.session.query(Refill).count() == 0
    [vessel] = vessels(bar)
    assert vessel['filled_at'] == 0
    # And it is on the pump regardless: the bar goes on pouring from a bottle
    # nobody has measured, which is the fallback the whole feature rests on.
    assert vessel['dispenser_id'] == 2
    assert pump(2).level_state == 1


def test_an_ordinary_fill_is_still_written_down(bar):
    scan(bar, '04A1', dispenser_id=1)
    assert db.session.query(Refill).count() == 1


def test_a_fill_of_nothing_written_before_the_fix_does_not_count(bar):
    """The rows already in somebody's database. Not deleted -- a refill is
    history and history is not rewritten -- but not read as a fill either."""
    db.session.add(Vessel('04B0', 'the jar', 0, 0))
    db.session.commit()
    [jar] = [g for g in db.session.query(Vessel).all() if g.label == 'the jar']
    db.session.add(Refill(vessel_id=jar.id, dispenser_id=2, ingredient_id=None,
                          volume_ml=0, capacity_ml=0, cost=0, at=1000,
                          by_user_id=None))
    db.session.commit()

    scan(bar, '04B0', dispenser_id=2)

    [vessel] = vessels(bar)
    assert vessel['filled_at'] == 0


def test_naming_a_shape_afterwards_fills_in_what_nobody_answered(bar):
    """A jug that went onto a pump before the bar had named its shape.

    Saying what it is now is how it gets its warnings, which is the whole use
    of the shape list after the fact -- the tag is already tapped and nobody is
    going to enter the jug again. Its size it already had: a vessel tapped onto
    a pump takes the size of the bottle that ingredient comes in.
    """
    from bartendro.model.vessel_type import VesselType
    mason = VesselType('1 L Mason', 1000)
    mason.low_ml = 150
    mason.out_ml = 40
    db.session.add(mason)
    db.session.add(Vessel('04C0', 'the jar'))
    db.session.commit()
    scan(bar, '04C0', dispenser_id=1)

    [jar] = [v for v in vessels(bar) if v['label'] == 'the jar']
    assert (jar['low_ml'], jar['out_ml']) == (0, 0), "nobody had said"

    said = bar.post('/ws/vessels/%d' % jar['id'], json={'type_id': mason.id})
    assert said.status_code == 200
    assert (said.get_json()['low_ml'], said.get_json()['out_ml']) == (150, 40)
    assert said.get_json()['capacity_ml'] == jar['capacity_ml'], \
        "it already had a size, off the bottle the ingredient comes in"


def test_naming_a_shape_does_not_resize_a_jug_somebody_measured(bar):
    """The other half, and the one that would be a silent data loss.

    A vessel's figures are its own -- stamped from a shape when it was entered,
    and corrected since by whoever was standing in front of it. Filing it under
    a shape is not a licence to overwrite that.
    """
    from bartendro.model.vessel_type import VesselType
    mason = VesselType('1 L Mason', 1000)
    mason.low_ml = 150
    db.session.add(mason)
    db.session.add(Vessel('04C1', 'the odd one', 820))
    db.session.commit()
    scan(bar, '04C1', dispenser_id=1)

    [jar] = [v for v in vessels(bar) if v['label'] == 'the odd one']
    bar.post('/ws/vessels/%d' % jar['id'], json={'low_ml': 300})

    said = bar.post('/ws/vessels/%d' % jar['id'], json={'type_id': mason.id})
    assert said.get_json()['capacity_ml'] == 820, "measured, not assumed"
    assert said.get_json()['low_ml'] == 300
    assert said.get_json()['type_id'] == mason.id


def test_a_shape_that_does_not_exist_is_refused(bar):
    db.session.add(Vessel('04C2', 'the jar'))
    db.session.commit()
    scan(bar, '04C2', dispenser_id=1)
    [jar] = [v for v in vessels(bar) if v['label'] == 'the jar']

    assert bar.post('/ws/vessels/%d' % jar['id'],
                    json={'type_id': 9999}).status_code == 400


def test_a_vessel_on_a_pump_is_filled_to_its_whole_size(bar, options):
    """The headroom a drinking glass gets is not a thing a jug gets. Filling a
    jug to its capacity is what filling a jug means, and shorting every fill by
    a tenth would overstate what a pour costs and understate what is left."""
    db.session.add(Vessel('04B0', 'the jar', 1000, 0))
    db.session.commit()

    scan(bar, '04B0', dispenser_id=1)

    [vessel] = [v for v in vessels(bar) if v['label'] == 'the jar']
    assert (vessel['capacity_ml'], vessel['remaining_ml']) == (1000, 1000)
    assert vessel['filled_ml'] == 1000


# --- what a part fill costs ---------------------------------------------------
#
# A vessel is not a bottle. The price used to be taken flat -- the whole
# bottle's, whatever went in -- which was right only when the jug and the
# bottle happened to be the same size, and made every drink out of anything
# else wrong in whichever direction the sizes differed.

def test_half_a_bottle_costs_half_the_bottle(bar):
    """Eagle Rare is 750 ml at 30. Pouring 375 of it into a jug is 15."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)

    bar.post('/ws/vessels/%d/refill' % vessel['id'],
             json={'volume_ml': 375})

    assert vessels(bar)[0]['cost'] == 15


def test_a_jug_bigger_than_the_bottle_costs_more_than_one(bar):
    """Two litres of a 750 ml bottle is two and two thirds of them."""
    db.session.add(Vessel('04B0', 'the jug', 2000, 0))
    db.session.commit()
    scan(bar, '04B0', dispenser_id=1)

    [vessel] = [v for v in vessels(bar) if v['label'] == 'the jug']
    assert vessel['capacity_ml'] == 2000
    assert vessel['cost'] == pytest.approx(80)


def test_a_full_bottle_still_costs_a_bottle(bar):
    """The one case the flat price was right about, and it stays right."""
    scan(bar, '04A1', dispenser_id=1)
    assert vessels(bar)[0]['cost'] == 30


def test_a_price_cannot_be_typed_onto_a_vessel(bar):
    """One place a price is ever said, and it is the ingredient. A cost on the
    vessel was how a whole bottle's price got attached to half a bottle's
    worth, and there is no reading of it that a rate does not do better."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)

    bar.post('/ws/vessels/%d' % vessel['id'], json={'cost': 45})

    assert vessels(bar)[0]['cost'] == 30


def test_re_pricing_the_ingredient_reaches_the_next_fill_and_no_further(bar):
    """The stamp is the whole mechanism: what is standing on a pump tonight
    keeps the rate it was filled at."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    assert vessel['cost'] == 30

    db.session.get(Ingredient, 3).bottle_cost = 60
    db.session.commit()

    assert vessels(bar)[0]['cost'] == 30, "still what it was filled at"
    scan(bar, '04A1')
    assert vessels(bar)[0]['cost'] == 60, "and the next fill is today's"


def test_an_unpriced_ingredient_still_fills_for_nothing(bar):
    """Pump 2's ingredient has no catalogue bottle. Nothing to divide, so the
    fill goes in unpriced rather than guessed at."""
    db.session.add(Vessel('04B0', 'the jug', 1000, 0))
    db.session.commit()
    scan(bar, '04B0', dispenser_id=2)

    [vessel] = [v for v in vessels(bar) if v['label'] == 'the jug']
    assert vessel['cost'] == 0


def test_a_pump_will_not_be_loaded_over_a_tagged_vessel(bar):
    """The whole of the bug, refused at the door.

    Somebody said pump 1 held water while a tagged jug of vodka stood on it.
    The jug was not emptied, not taken off, and not asked -- it simply woke up
    called something else, still priced as vodka. A tagged vessel is a thing
    that can be picked up and put down, so saying what it holds is an act about
    the vessel, done where the vessel is.
    """
    scan(bar, '04A1', dispenser_id=1)

    refused = load(bar, 1, 11)

    assert refused.status_code == 409
    assert vessels(bar)[0]['ingredient_id'] == 3, "still what it was"


def test_repurposing_it_drops_the_old_liquid_s_price_at_once(bar):
    """Not at the next fill -- at once. The stamp is what the vodka cost, and
    a jug of water wearing it bills water at vodka's rate for every pour
    between the repurposing and whenever somebody next tops it up."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    assert vessel['cost'] == 30

    bar.post('/ws/vessels/%d' % vessel['id'], json={'ingredient_id': 11})

    assert vessels(bar)[0]['cost'] == 0


def test_and_the_pump_follows_the_jug(bar):
    """The mirror, from the end somebody actually touches. What a pump holds
    is a copy of what is standing on it, so correcting the jug corrects the
    menu rather than leaving the two to disagree."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)

    bar.post('/ws/vessels/%d' % vessel['id'], json={'ingredient_id': 11})

    assert pump(1).ingredient_id == 11


def test_the_bottles_page_repurposes_a_jug_the_same_way(bar):
    """The other end of the same act. Somebody who says this jug holds
    cranberry has repurposed it just as surely as somebody who said it on the
    pump, and the price has to follow from either direction."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)

    bar.post('/ws/vessels/%d' % vessel['id'], json={'ingredient_id': 11})

    assert vessels(bar)[0]['cost'] == 0


def test_and_the_next_fill_is_priced_at_the_new_one(bar):
    """Which is the point: Eagle Rare is 750 at 30, and pump 2's ingredient
    has no catalogue bottle at all, so repurposing to it fills for nothing
    rather than for Eagle Rare's money."""
    scan(bar, '04A1', dispenser_id=1)
    [vessel] = vessels(bar)
    bar.post('/ws/vessels/%d' % vessel['id'], json={'ingredient_id': 11})
    bar.post('/ws/vessels/%d/refill' % vessel['id'], json={})

    assert vessels(bar)[0]['cost'] == 0


# --- the partial fill ---------------------------------------------------------
#
# The button beside the full one, for the time there was only two litres of
# juice for a four-litre jug. What it sends is a volume and `top_up`, because
# people know what they poured rather than what a jug now contains.

def test_a_partial_fill_adds_to_what_is_counted(bar):
    """The jug starts with the 750 a bottle of Eagle Rare put in it."""
    jug = a_jug(bar)

    body = fill(bar, jug, volume_ml=2000, top_up=True).get_json()

    assert body['remaining_ml'] == pytest.approx(2750)
    assert body['filled_ml'] == pytest.approx(2750)


def test_and_leaves_the_pump_readable_rather_than_empty(bar, options):
    """The case it exists for. A jug poured into and not declared reads as
    whatever was left -- near nothing, once it has run dry -- and a pump
    reading empty takes its ingredient off the menu while two litres of it are
    standing on the machine.

    Sensors off, which is the configuration the count exists for: with them on
    the hardware is asked and none of this is consulted."""
    options.use_liquid_level_sensors = False
    jug = a_jug(bar)
    db.session.get(Vessel, jug).remaining_ml = 0
    db.session.commit()
    assert levels.state_of(pump(1)) == levels.LEVEL_OUT

    fill(bar, jug, volume_ml=2000, top_up=True)

    assert levels.state_of(pump(1)) == levels.LEVEL_OK


def test_a_partial_fill_is_priced_as_a_part(bar):
    """Not a bottle, and not a jugful. Two litres at Eagle Rare's 0.04, plus
    the 750 already in it at the rate it went in at."""
    jug = a_jug(bar)

    body = fill(bar, jug, volume_ml=2000, top_up=True).get_json()

    assert body['cost'] == pytest.approx(80 + 30)


def test_a_partial_fill_cannot_go_past_the_brim(bar):
    jug = a_jug(bar)
    assert fill(bar, jug, volume_ml=3500, top_up=True).status_code == 400


def test_correcting_a_vessel_refuses_the_fields_that_enter_one(bar):
    """`count` and `fill` are create-only and share a draft with the save.

    A field that quietly does nothing on one half of an endpoint pair is how
    those two came to disagree about `capacity_ml`; this one says so instead.
    """
    scan(bar, '04A1', dispenser_id=1)
    vessel = vessels(bar)[0]['id']

    refused = bar.post('/ws/vessels/%d' % vessel, json={'fill': True})

    assert refused.status_code == 400
    assert 'refill' in refused.get_data(as_text=True)
