# -*- coding: utf-8 -*-
"""What a drink cost, and why the answer survives the next bottle.

The whole model is two numbers on an ingredient -- what the bottle holds and
what it cost -- and a copy of the resulting price written onto every pour as
it happens. That copy is the entire point: a bar that buys the same gin
cheaper next month must not thereby rewrite what last month cost.

The other half of the design is that unpriced is not free. A total that
quietly treats a bottle nobody has priced as costing nothing is a total
somebody will believe, so the reply carries a flag saying whether the figure
is real, and a drink is priced only when every part of it is.
"""
import time

import pytest

from bartendro import app, db
from bartendro.model.ingredient import Ingredient
from bartendro.model.pour import Pour, PourIngredient
from bartendro.model.user import User, ROLE_ADMIN, ROLE_GUEST

NOW = int(time.time())


@pytest.fixture
def bar(client):
    """A gin priced at 24 for a 750 ml bottle, and a tonic nobody has priced."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    gin = Ingredient(name='Gin', desc='', abv=40)
    gin.id = 1
    gin.bottle_ml = 750
    gin.bottle_cost = 24
    db.session.add(gin)

    tonic = Ingredient(name='Tonic', desc='', abv=0)
    tonic.id = 2
    db.session.add(tonic)

    for name, role in (('karl', ROLE_ADMIN), ('sam', ROLE_GUEST)):
        user = User(name, role, NOW)
        user.set_password('boozemeup')
        db.session.add(user)
    db.session.commit()

    yield client, {u.name: u.id for u in db.session.query(User).all()}
    app.config['LOGIN_DISABLED'] = was_disabled


def login(client, name):
    return client.post('/ws/session',
                       json={'name': name, 'password': 'boozemeup'})


def add_pour(who, lines, when=None):
    """lines is [(ingredient_id, ml, cost)] -- cost None for not recorded."""
    row = Pour(time=when or NOW, drink_name='G&T',
               size_ml=int(sum(ml for _, ml, _ in lines)), user_id=who)
    db.session.add(row)
    db.session.flush()
    for ingredient_id, ml, cost in lines:
        db.session.add(PourIngredient(pour_id=row.id,
                                      ingredient_id=ingredient_id,
                                      ml=ml, cost=cost))
    db.session.commit()
    return row


# --- the price on the bottle ------------------------------------------------

def test_a_bottle_with_a_price_has_a_price_per_ml(bar):
    client, _ = bar
    login(client, 'karl')
    gin = [i for i in client.get('/ws/ingredients').get_json()
           if i['name'] == 'Gin'][0]
    assert gin['priced'] is True
    assert gin['cost_per_ml'] == pytest.approx(24 / 750)


def test_a_bottle_nobody_has_priced_is_not_free(bar):
    client, _ = bar
    login(client, 'karl')
    tonic = [i for i in client.get('/ws/ingredients').get_json()
             if i['name'] == 'Tonic'][0]
    assert tonic['priced'] is False
    assert tonic['cost_per_ml'] == 0


def test_a_size_without_a_price_prices_nothing(bar):
    """Half the pair is not a price, and must not divide by the other half."""
    client, _ = bar
    login(client, 'karl')
    client.post('/ws/ingredients/2/bottle', json={'bottle_ml': 1000})
    tonic = [i for i in client.get('/ws/ingredients').get_json()
             if i['name'] == 'Tonic'][0]
    assert tonic['bottle_ml'] == 1000
    assert tonic['priced'] is False


# --- loading a new bottle ---------------------------------------------------

def test_loading_a_new_bottle_sets_the_price_from_here_on(bar):
    client, _ = bar
    login(client, 'karl')
    assert client.post('/ws/ingredients/1/bottle',
                       json={'bottle_ml': 700, 'bottle_cost': 31}
                       ).status_code == 200
    gin = db.session.get(Ingredient, 1)
    assert gin.bottle_ml == 700
    assert gin.bottle_cost == 31
    assert gin.bottle_priced_at > 0


def test_a_new_bottle_does_not_change_what_has_already_been_poured(bar):
    """The reason any of this is recorded rather than derived."""
    client, people = bar
    add_pour(people['sam'], [(1, 50, 50 * 24 / 750)])
    login(client, 'karl')
    before = client.get('/ws/pours').get_json()['cost']

    client.post('/ws/ingredients/1/bottle',
                json={'bottle_ml': 750, 'bottle_cost': 96})

    after = client.get('/ws/pours').get_json()
    assert after['cost'] == before
    assert after['pours'][0]['cost'] == pytest.approx(1.6, abs=0.01)


def test_only_what_was_sent_is_changed(bar):
    """So the size can be corrected without re-entering the price."""
    client, _ = bar
    login(client, 'karl')
    client.post('/ws/ingredients/1/bottle', json={'bottle_cost': 30})
    gin = db.session.get(Ingredient, 1)
    assert gin.bottle_cost == 30
    assert gin.bottle_ml == 750


def test_loading_a_bottle_leaves_the_rest_of_the_row_alone(bar):
    """The ordinary save writes brand and abv whether or not they were sent,
    which is exactly why this is a separate address."""
    client, _ = bar
    login(client, 'karl')
    gin = db.session.get(Ingredient, 1)
    gin.brand = 'Tanqueray'
    db.session.commit()

    client.post('/ws/ingredients/1/bottle', json={'bottle_cost': 30})
    gin = db.session.get(Ingredient, 1)
    assert gin.brand == 'Tanqueray'
    assert gin.abv == 40


def test_a_guest_cannot_reprice_the_bar(bar):
    client, _ = bar
    login(client, 'sam')
    assert client.post('/ws/ingredients/1/bottle',
                       json={'bottle_cost': 0.01}).status_code in (401, 403)


def test_pricing_something_that_does_not_exist_is_a_404(bar):
    client, _ = bar
    login(client, 'karl')
    assert client.post('/ws/ingredients/999/bottle',
                       json={'bottle_cost': 5}).status_code == 404


# --- what a pour cost -------------------------------------------------------

def test_a_pour_records_what_it_cost_at_the_time(bar):
    client, people = bar
    add_pour(people['sam'], [(1, 30, 0.96)])
    login(client, 'karl')
    pour = client.get('/ws/pours').get_json()['pours'][0]
    assert pour['cost_known'] is True
    assert pour['cost'] == pytest.approx(0.96)


def test_one_unpriced_ingredient_makes_the_whole_drink_unpriced(bar):
    """An understatement presented as a total is worse than admitting a gap."""
    client, people = bar
    add_pour(people['sam'], [(1, 50, 1.6), (2, 100, None)])
    login(client, 'karl')
    body = client.get('/ws/pours').get_json()
    assert body['pours'][0]['cost_known'] is False
    assert body['pours'][0]['cost'] == 0
    assert body['cost'] == 0
    assert body['priced'] == 0


def test_the_total_says_how_many_of_its_rows_it_could_price(bar):
    client, people = bar
    add_pour(people['sam'], [(1, 30, 0.96)])
    add_pour(people['sam'], [(2, 100, None)])
    login(client, 'karl')
    body = client.get('/ws/pours').get_json()
    assert body['priced'] == 1
    assert len(body['pours']) == 2
    assert body['cost'] == pytest.approx(0.96)


def test_an_old_pour_falls_back_to_the_price_on_the_bottle_now(bar):
    """A row written before costs were recorded has no figure of its own, and
    the current price is the only guess available."""
    client, people = bar
    add_pour(people['sam'], [(1, 750, None)])
    login(client, 'karl')
    pour = client.get('/ws/pours').get_json()['pours'][0]
    assert pour['cost_known'] is True
    assert pour['cost'] == pytest.approx(24, abs=0.01)


def test_a_guest_sees_what_their_own_evening_cost(bar):
    client, people = bar
    add_pour(people['sam'], [(1, 30, 0.96)])
    login(client, 'sam')
    body = client.get('/ws/pours/me').get_json()
    assert body['cost'] == pytest.approx(0.96)


# --- pouring for real -------------------------------------------------------

def test_pouring_writes_the_price_and_the_strength_down(bar):
    """End to end: the cost lands on the line at the moment of the pour.

    Written through the function that logs a pour rather than by constructing
    rows by hand, because the snapshot happening at all depends on that one
    place doing it.
    """
    from bartendro.view.ws.drink import _record_pour

    with app.test_request_context():
        _record_pour(None, {1: 60.0}, 60, when=NOW)

    line = db.session.query(PourIngredient).one()
    assert line.abv == 40
    assert line.cost == pytest.approx(60 * 24 / 750)


def test_pouring_something_unpriced_writes_no_price(bar):
    from bartendro.view.ws.drink import _record_pour

    with app.test_request_context():
        _record_pour(None, {2: 100.0}, 100, when=NOW)

    line = db.session.query(PourIngredient).one()
    assert line.cost is None
    assert line.abv == 0


# --- what a period cost -----------------------------------------------------

def test_the_report_adds_up_what_went_through_the_pumps(bar):
    client, people = bar
    add_pour(people['sam'], [(1, 30, 0.96)])
    add_pour(people['sam'], [(1, 60, 1.92)])
    login(client, 'karl')
    body = client.get('/ws/reports/pours').get_json()
    assert body['cost'] == pytest.approx(2.88)
    assert body['cost_known'] is True


def test_the_report_will_not_call_a_partial_sum_a_total(bar):
    client, people = bar
    add_pour(people['sam'], [(1, 30, 0.96), (2, 100, None)])
    login(client, 'karl')
    body = client.get('/ws/reports/pours').get_json()
    assert body['cost_known'] is False
    # The figure is still given, because a floor is worth something -- it is
    # the claim that it is a total which would be false.
    assert body['cost'] == pytest.approx(0.96)


def test_the_report_prices_each_ingredient_separately(bar):
    client, people = bar
    add_pour(people['sam'], [(1, 30, 0.96), (2, 100, None)])
    login(client, 'karl')
    rows = {r['name']: r for r in client.get('/ws/reports/pours').get_json()['top_ingredients']}
    assert rows['Gin']['cost_known'] is True
    assert rows['Gin']['cost'] == pytest.approx(0.96)
    assert rows['Tonic']['cost_known'] is False
    assert rows['Tonic']['cost'] == 0


def test_the_report_falls_back_to_the_price_on_the_bottle_now(bar):
    client, people = bar
    add_pour(people['sam'], [(1, 750, None)])
    login(client, 'karl')
    body = client.get('/ws/reports/pours').get_json()
    assert body['cost_known'] is True
    assert body['cost'] == pytest.approx(24, abs=0.01)


def test_a_quiet_period_costs_nothing_rather_than_being_unpriceable(bar):
    client, _ = bar
    login(client, 'karl')
    body = client.get('/ws/reports/pours').get_json()
    assert body['cost'] == 0
    assert body['cost_known'] is True


# --- priced from the bottle that actually served it ---------------------------
#
# `bottle_cost` lives on the ingredient, so two pumps of the same gin shared one
# price -- and they are two bottles, bought separately, quite possibly for
# different money. The vessel on the pump is where a price belongs, and until
# the pour log recorded which pump served a line there was no way to reach it.

@pytest.fixture
def pumps(bar):
    """Two pumps of the same gin, each with a vessel of its own."""
    from bartendro.model.vessel import Vessel
    from bartendro.model.dispenser import Dispenser

    client, users = bar
    for number in (1, 2):
        pump = Dispenser(db.session.get(Ingredient, 1))
        pump.id = number
        db.session.add(pump)
    db.session.commit()
    return client


def put_on(pump_id, cost, capacity=750, uid=None, filled=None):
    """A vessel on a pump, filled to the top unless told otherwise.

    `filled` is what actually went in, which is what the price is divided by.
    It is the capacity for a bottle filled to its neck and is not for a jug
    somebody decanted three cartons into.
    """
    from bartendro.model.vessel import Vessel
    from bartendro.model.dispenser import Dispenser

    went_in = capacity if filled is None else filled
    vessel = Vessel(uid or 'V%d' % pump_id, '', ingredient_id=1,
                    capacity_ml=capacity, cost=cost, created_at=0)
    vessel.filled_ml = went_in
    vessel.remaining_ml = went_in
    db.session.add(vessel)
    db.session.flush()
    db.session.get(Dispenser, pump_id).vessel_id = vessel.id
    db.session.commit()
    return vessel


def pour_from(pump_id, ml=60.0):
    from bartendro.view.ws.drink import _record_pour

    with app.test_request_context():
        _record_pour(None, {1: ml}, ml, {1: pump_id}, when=NOW)
    return db.session.query(PourIngredient).order_by(
        PourIngredient.id.desc()).first()


def test_the_vessel_on_the_pump_sets_the_price(pumps):
    put_on(1, cost=30)
    assert pour_from(1).cost == pytest.approx(60 * 30 / 750)


def test_a_part_filled_vessel_is_priced_by_what_went_into_it(pumps):
    """Three litres of juice in a four-litre jug cost what three litres cost.

    The old arithmetic divided by the vessel's capacity and assumed every fill
    reached the neck -- true of a bottle of gin, and a quarter too cheap for a
    jug somebody decanted three cartons into.
    """
    put_on(1, cost=7.20, capacity=4000, filled=3000)
    assert pour_from(1).cost == pytest.approx(60 * 7.20 / 3000)


def test_a_vessel_nobody_has_filled_has_no_price(pumps):
    """Unpriced and free are different facts. A capacity and a cost with no
    fill behind them is a vessel somebody described and never stocked."""
    vessel = put_on(1, cost=30, filled=0)
    assert vessel.cost_per_ml is None


def test_two_bottles_of_the_same_thing_can_cost_different_money(pumps):
    """The reason this exists. One ingredient, one catalogue price, two pumps,
    two real bottles bought at two prices."""
    put_on(1, cost=30)
    put_on(2, cost=18)

    assert pour_from(1).cost == pytest.approx(60 * 30 / 750)
    assert pour_from(2).cost == pytest.approx(60 * 18 / 750)


def test_a_pump_with_no_vessel_falls_back_to_the_catalogue(pumps):
    """The everyday answer, and the one an untagged machine always gets."""
    assert pour_from(1).cost == pytest.approx(60 * 24 / 750)


def test_a_vessel_nobody_has_priced_falls_back_too(pumps):
    put_on(1, cost=0)
    assert pour_from(1).cost == pytest.approx(60 * 24 / 750)


def test_a_vessel_of_unknown_size_falls_back_as_well(pumps):
    """A price with nothing to divide it by is not a price per millilitre."""
    put_on(1, cost=30, capacity=0)
    assert pour_from(1).cost == pytest.approx(60 * 24 / 750)


def test_unpriced_either_way_stays_unpriced(pumps):
    """Still not free. The whole point of the flag the reports carry."""
    gin = db.session.get(Ingredient, 1)
    gin.bottle_cost = 0
    db.session.commit()
    put_on(1, cost=0)

    assert pour_from(1).cost is None


def test_the_strength_still_comes_from_the_liquid(pumps):
    """What a thing costs is a fact about the bottle; how strong it is is not."""
    put_on(1, cost=30)
    assert pour_from(1).abv == 40


def test_repricing_the_vessel_leaves_what_was_poured_alone(pumps):
    vessel = put_on(1, cost=30)
    before = pour_from(1).cost

    vessel.cost = 60
    db.session.commit()
    after = pour_from(1).cost

    assert before == pytest.approx(60 * 30 / 750)
    assert after == pytest.approx(60 * 60 / 750)


# --- the jug that was something else last week --------------------------------
#
# A vessel's price is a stamp taken when it was filled, and repurposing a pump
# on the dispensers page moved the ingredient without moving the stamp. The jug
# went on charging for the vodka it used to hold: a glass of tap water came off
# pump 1 at eight pence a millilitre and the orders page totalled it, cheerfully
# and to two decimal places.

def pour_of(ingredient_id, pump_id, ml=60.0):
    from bartendro.view.ws.drink import _record_pour

    with app.test_request_context():
        _record_pour(None, {ingredient_id: ml}, ml, {ingredient_id: pump_id},
                     when=NOW)
    return db.session.query(PourIngredient).order_by(
        PourIngredient.id.desc()).first()


def repurpose(client, vessel, ingredient_id):
    """Say a jug holds something else, where that is now said: on the vessel.

    It used to be said on the pump, and that was the bug -- a jug could be
    relabelled without anybody touching it. The pump follows from here.
    """
    return client.post('/ws/containers/%d' % vessel.id,
                       json={'ingredient_id': ingredient_id})


def test_a_repurposed_jug_stops_charging_for_what_it_used_to_hold(pumps):
    """Gin out, tonic in. Tonic has no catalogue price, so the answer is that
    there is no answer -- not the gin's rate applied to tonic."""
    vessel = put_on(1, cost=30)
    login(pumps, 'karl')

    repurpose(pumps, vessel, 2)

    assert pour_of(2, 1).cost is None


def test_and_the_orders_page_says_so_rather_than_inventing_a_total(pumps):
    """The screen this was reported from. Unpriced has to reach it as a gap,
    because a figure there is one somebody will add up."""
    vessel = put_on(1, cost=30)
    login(pumps, 'karl')
    repurpose(pumps, vessel, 2)
    pour_of(2, 1)

    body = pumps.get('/ws/pours').get_json()
    assert body['pours'][0]['cost_known'] is False


def test_repricing_the_catalogue_still_leaves_a_standing_jug_alone(pumps):
    """The rule the fix must not break. A vessel is re-stamped when the liquid
    in it changes and at no other time, or last month's gin quietly becomes
    this month's -- so a save that changes nothing must change nothing."""
    vessel = put_on(1, cost=30)
    login(pumps, 'karl')
    db.session.get(Ingredient, 1).bottle_cost = 48
    db.session.commit()

    repurpose(pumps, vessel, 1)

    assert pour_of(1, 1).cost == pytest.approx(60 * 30 / 750)
