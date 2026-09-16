# -*- coding: utf-8 -*-
"""Pour history, read back."""
from datetime import datetime
from types import SimpleNamespace

import pytest

from bartendro import db
from bartendro.model.drink import Drink
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.drink_name import DrinkName
from bartendro.model.ingredient import Ingredient
from bartendro.model.pour import Pour, PourIngredient

#: A fixed instant to pretend it is.
#:
#: These tests count chart columns, and a column is an hour or a calendar day
#: -- so the answers move depending on where the real clock happens to sit.
#: Run in the first hour after midnight, "an hour ago" and "now" fall on
#: different dates and a day chart grows a column; run across the top of an
#: hour, an hour chart does the same. Both failed for nobody's change.
#:
#: Mid-afternoon, so every offset the fixture pours at stays on one side of a
#: boundary, and fixed rather than relative, so the suite gives the same
#: answer at 3pm as at five past midnight.
NOW = int(datetime(2026, 1, 15, 15, 30).timestamp())
HOUR = 3600


@pytest.fixture(autouse=True)
def frozen(monkeypatch):
    """Make the reports agree with the fixture about what time it is.

    The chart runs to now rather than to the last pour, so the endpoint's
    clock has to be the same one the pours were written against. `report` uses
    the time module for exactly one thing, so the name is replaced there
    rather than the clock patched out from under everything else.
    """
    from bartendro.view.ws import report

    monkeypatch.setattr(report, 'time', SimpleNamespace(time=lambda: NOW))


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

    def pour(made, when, size_ml, lines):
        """One pour, and what actually left the bottles. `made` None is a shot."""
        row = Pour(time=when,
                   drink_id=made.id if made else None,
                   drink_name=made.name.name if made else '',
                   size_ml=size_ml)
        db.session.add(row)
        db.session.flush()
        for ingredient_id, ml in lines.items():
            db.session.add(PourIngredient(pour_id=row.id,
                                          ingredient_id=ingredient_id, ml=ml))
        return row

    old_fashioned = drink('Old Fashioned', [3])
    martini = drink('Martini', [11])
    db.session.flush()

    pour(old_fashioned, NOW - HOUR, 90, {3: 90})
    pour(old_fashioned, NOW - 2 * HOUR, 90, {3: 90})
    pour(martini, NOW - 72 * HOUR, 120, {11: 120})
    pour(None, NOW - HOUR, 44, {3: 44})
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


def test_ingredient_volumes_are_what_actually_left_the_bottles(history):
    """The restocking question, which the report used to answer with zero.

    It worked the volumes out by joining the log to the recipe as it stood --
    and then reported `0 AS ml` for every drink ingredient regardless, so only
    shots ever contributed. Two 90 ml Old Fashioneds and a 44 ml shot is 224 ml
    of bourbon off the shelf.
    """
    _, body = report(history, '?hours=24')
    volumes = {i['name']: i['volume_ml'] for i in body['top_ingredients']}
    assert volumes['Eagle Rare'] == 224


def test_editing_a_recipe_does_not_rewrite_what_was_poured(history):
    """What went in the glass was settled the moment it was poured."""
    from bartendro.model.drink import Drink as DrinkModel

    old_fashioned = db.session.query(DrinkModel).join(DrinkName, DrinkModel.name_id == DrinkName.id) \
                              .filter(DrinkName.name == 'Old Fashioned').one()
    for line in list(old_fashioned.ingredients):
        db.session.delete(line)
    db.session.add(DrinkIngredient(drink=old_fashioned,
                                   ingredient=db.session.get(Ingredient, 11), value=1))
    db.session.commit()

    _, body = report(history, '?hours=24')
    volumes = {i['name']: i['volume_ml'] for i in body['top_ingredients']}
    assert volumes['Eagle Rare'] == 224, "the bourbon still left the bottle"
    assert "Tito's" not in volumes, "swapping the recipe does not pour vodka retroactively"


def test_a_deleted_recipe_keeps_its_place_in_the_history(history):
    from bartendro.model.drink import Drink as DrinkModel

    martini = db.session.query(DrinkModel).join(DrinkName, DrinkModel.name_id == DrinkName.id) \
                        .filter(DrinkName.name == 'Martini').one()
    assert history.delete('/ws/recipe/%d' % martini.id).status_code == 200

    _, body = report(history, '?hours=96')
    names = {d['name']: d['count'] for d in body['top_drinks']}
    assert names == {'Old Fashioned': 2, 'Martini': 1}
    # The totals and the breakdown have to agree. An orphaned log row used to
    # count in one and vanish from the other, with nothing saying why.
    assert body['drinks']['count'] == sum(names.values())


def test_a_fixed_window_works_too(history):
    _, body = report(history, '?begin=%d&end=%d' % (NOW - 4 * HOUR, NOW))
    assert body['drinks']['count'] == 2


def test_a_long_period_is_charted_a_day_at_a_time(history):
    """One column per day, from the first pour to now.

    To now, and not to the last pour: a bar that has sold nothing since
    Tuesday should see the quiet days since, rather than a chart that stops at
    the last thing it did and looks busy.
    """
    from datetime import date

    _, body = report(history, '?hours=96')
    assert body['bucket'] == 'day'
    first = date.fromtimestamp(NOW - 72 * HOUR)
    assert len(body['series']) == (date.fromtimestamp(NOW) - first).days + 1
    # Every pour, shots included: the chart says what the machine did, and a
    # line that ignores shots disagrees with the shot tally beside it.
    assert sum(b['count'] for b in body['series']) == 4


def test_the_quiet_days_in_between_are_drawn_as_zeroes(history):
    """The flat patch is the information.

    GROUP BY produces no row for a day nobody drank on, so a chart built
    straight off it closes the gap and makes two days apart look adjacent --
    a quiet Tuesday becomes indistinguishable from a busy one.
    """
    _, body = report(history, '?hours=96')
    counts = [b['count'] for b in body['series']]
    assert counts[0] == 1  # the Martini, three days back
    assert counts[-1] == 3  # two Old Fashioneds and a shot, tonight
    assert 0 in counts[1:-1]


def test_the_columns_run_forwards_and_never_repeat(history):
    _, body = report(history, '?hours=96')
    stamps = [b['at'] for b in body['series']]
    assert stamps == sorted(stamps)
    assert len(set(stamps)) == len(stamps)


def test_a_night_is_charted_an_hour_at_a_time(history):
    """A party happens inside one day, so days are the wrong unit for it."""
    _, body = report(history, '?hours=6')
    assert body['bucket'] == 'hour'
    # Two hours back, one hour back, and the hour it is now.
    assert len(body['series']) == 3
    assert sum(b['count'] for b in body['series']) == 3


def test_the_chart_runs_up_to_now_even_if_nothing_has_been_poured_yet(history):
    """A board on a wall has to show the present.

    Ending at the last pour would leave the current hour off the chart until
    somebody ordered something, so a lull would look like the party had been
    over for as long as it lasted.
    """
    _, body = report(history, '?hours=6')
    this_hour = datetime.fromtimestamp(NOW).replace(
        minute=0, second=0, microsecond=0)
    assert body['series'][-1]['at'] == int(this_hour.timestamp())
    assert body['series'][-1]['count'] == 0, "the hour nobody has drunk in yet"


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


# --- running without hardware ----------------------------------------------

def test_the_status_says_whether_the_machine_is_pretending(tree, options, globals_stub):
    """The one thing someone checks before wondering why nothing poured."""
    body = tree.get('/ws/status').get_json()
    assert 'software_only' in body


def test_a_restart_is_scheduled_rather_than_done_mid_request(tree, options, monkeypatch):
    """Restarting before the response is sent looks like a crash."""
    import subprocess as sp
    from bartendro.view.ws import misc

    started = []
    monkeypatch.setattr(misc.subprocess, 'Popen',
                        lambda *a, **k: started.append(a[0]) or sp.CompletedProcess(a[0], 0))

    res = tree.post('/ws/restart')
    assert res.status_code == 200
    assert res.get_json() == {'restarting': True}

    # The work happens on a thread a moment later, so the answer arrives first.
    import time
    for _ in range(40):
        if started:
            break
        time.sleep(0.05)
    assert started and started[0][:2] == ['systemctl', 'restart']
