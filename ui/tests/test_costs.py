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
