# -*- coding: utf-8 -*-
"""Pour history, read back."""
import time

import pytest

from bartendro import db
from bartendro.model.drink import Drink
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.drink_log import DrinkLog
from bartendro.model.drink_name import DrinkName
from bartendro.model.ingredient import Ingredient
from bartendro.model.shot_log import ShotLog

NOW = int(time.time())
HOUR = 3600


@pytest.fixture
def history(tree, options, globals_stub, client):
    """A night's pouring: two Old Fashioneds now, one Martini three days back."""
    def drink(name, ingredient_ids):
        d = Drink()
        d.name = DrinkName(name, name)
        d.desc = ''
        d.available = True
        d.popular = False
        db.session.add(d)
        db.session.flush()
        for i in ingredient_ids:
            db.session.add(DrinkIngredient(drink=d, ingredient=db.session.get(Ingredient, i), value=1))
        return d

    old_fashioned = drink('Old Fashioned', [3])
    martini = drink('Martini', [11])
    db.session.flush()

    DrinkLog(old_fashioned.id, NOW - HOUR, 90)
    DrinkLog(old_fashioned.id, NOW - 2 * HOUR, 90)
    DrinkLog(martini.id, NOW - 72 * HOUR, 120)
    ShotLog(3, NOW - HOUR, 44)
    db.session.commit()
    return client


def report(client, query=''):
    res = client.get('/ws/reports/pours%s' % query)
    return res.status_code, res.get_json()


def test_a_rolling_window_counts_only_what_is_inside_it(history):
    code, body = report(history, '?hours=24')
    assert code == 200
    assert body['drinks'] == {'count': 2, 'volume_ml': 180}


def test_a_wider_window_reaches_further_back(history):
    _, body = report(history, '?hours=96')
    assert body['drinks'] == {'count': 3, 'volume_ml': 300}


def test_zero_hours_means_everything(history):
    _, body = report(history, '?hours=0')
    assert body['drinks']['count'] == 3


def test_shots_are_counted_apart_from_drinks(history):
    # Fifteen test shots from stocking the machine should not read as fifteen
    # drinks served.
    _, body = report(history, '?hours=24')
    assert body['drinks']['count'] == 2
    assert body['shots'] == {'count': 1, 'volume_ml': 44}


def test_the_top_drink_is_the_one_poured_most(history):
    _, body = report(history, '?hours=96')
    assert [(d['name'], d['count']) for d in body['top_drinks']] == [
        ('Old Fashioned', 2), ('Martini', 1)]


def test_ingredients_count_drinks_and_shots_together(history):
    _, body = report(history, '?hours=24')
    top = {i['name']: i['count'] for i in body['top_ingredients']}
    # Two Old Fashioneds plus a shot of the same bourbon.
    assert top['Eagle Rare'] == 3


def test_a_fixed_window_works_too(history):
    _, body = report(history, '?begin=%d&end=%d' % (NOW - 4 * HOUR, NOW))
    assert body['drinks']['count'] == 2


def test_days_are_broken_out_for_a_chart(history):
    _, body = report(history, '?hours=96')
    assert len(body['by_day']) == 2
    assert sum(d['count'] for d in body['by_day']) == 3


def test_an_empty_period_reports_zeroes_rather_than_nothing(history):
    _, body = report(history, '?begin=%d&end=%d' % (NOW - 400 * HOUR, NOW - 300 * HOUR))
    assert body['drinks'] == {'count': 0, 'volume_ml': 0}
    assert body['top_drinks'] == []


def test_nonsense_is_refused_rather_than_guessed_at(history):
    assert report(history, '?hours=soon')[0] == 400
    assert report(history, '?hours=-3')[0] == 400
    assert report(history, '?begin=%d&end=%d' % (NOW, NOW - HOUR))[0] == 400


def test_the_debug_page_answers_even_with_no_hardware(tree, options, globals_stub, client):
    """The reason to be looking at it is usually that something is broken."""
    res = client.get('/ws/debug')
    assert res.status_code == 200
    body = res.get_json()
    assert set(body) >= {'state', 'startup_log', 'log', 'counts', 'system', 'dispensers'}
    assert body['system']['hostname']
    assert body['counts'] == {'drinks_poured': 0, 'shots_poured': 0}


def test_trending_needs_no_login_and_says_only_what_is_popular(history):
    res = history.get('/ws/trending?hours=24')
    assert res.status_code == 200
    body = res.get_json()
    assert [(d['name'], d['count']) for d in body['drinks']] == [('Old Fashioned', 2)]
    # No volumes and no ingredients: how the bar is stocked is nobody's business
    # on a screen anyone can walk up to.
    assert set(body['drinks'][0]) == {'drink_id', 'name', 'count'}


def test_trending_refuses_nonsense_the_same_way(history):
    assert history.get('/ws/trending?hours=never').status_code == 400
