# -*- coding: utf-8 -*-
"""What gets written down when a drink is poured.

Two histories were folded into `pour`: drink_log, and the shot_log that
existed only because changing the schema had been avoided. What is new is
`pour_ingredient` -- what actually left the bottles, recorded at the one moment
it is known rather than reconstructed afterwards from a recipe that may have
changed since.

There used to be two places that could write a log row -- the mixer, when it
was handed a drink, and the pour endpoint afterwards -- so the endpoints passed
None to the mixer to avoid being counted twice. That worked, at the cost of the
machine's own log recording every cocktail as an anonymous "custom drink", and
it left a trap: handing the mixer the drink to fix the name would have quietly
doubled every pour in the history.
"""
from types import SimpleNamespace

import pytest

from bartendro import app, db
from bartendro.error import BartendroCantPourError
from bartendro.model.dispenser import Dispenser
from bartendro.model.drink import Drink
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.pour import Pour, PourIngredient
from bartendro.model.drink_name import DrinkName
from bartendro.model.ingredient import Ingredient

EAGLE_RARE = 3
TITOS = 11


@pytest.fixture
def bar(tree, options, globals_stub, client, monkeypatch):
    """One drink on the menu, two bottles loaded, and a mixer that records."""
    options.use_liquid_level_sensors = False

    drink = Drink()
    drink.name = DrinkName('Boulevardier', 'Boulevardier')
    drink.desc = ''
    drink.available = True
    drink.popular = False
    db.session.add(drink)
    db.session.flush()
    for ingredient_id in (EAGLE_RARE, TITOS):
        db.session.add(DrinkIngredient(
            drink=drink, ingredient=db.session.get(Ingredient, ingredient_id), value=1))

    for number, ingredient_id in enumerate((EAGLE_RARE, TITOS), start=1):
        d = Dispenser(db.session.get(Ingredient, ingredient_id))
        d.id = number
        d.level_state = 1
        db.session.add(d)
    db.session.commit()

    handed = []
    # What the real mixer reports back: which pump served each ingredient. The
    # stub answers for the loadout above -- Eagle Rare on 1, Tito's on 2 -- so
    # a test can tell "the log wrote down what it was told" apart from "the log
    # guessed and happened to be right".
    served = {EAGLE_RARE: 1, TITOS: 2}

    def make_drink(drink_arg, recipe, fast=False):
        handed.append(drink_arg)
        return {i: served[i] for i in recipe if i in served}

    monkeypatch.setattr(app, 'mixer',
                        SimpleNamespace(make_drink=make_drink), raising=False)
    return SimpleNamespace(client=client, drink_id=drink.id, handed=handed,
                           served=served)


def logs():
    db.session.expire_all()
    return db.session.query(Pour).order_by(Pour.id).all()


def lines(pour):
    """What the pumps were told, as {ingredient_id: ml}."""
    rows = db.session.query(PourIngredient).filter_by(pour_id=pour.id).all()
    return {r.ingredient_id: r.ml for r in rows}


def test_a_pour_is_recorded_once(bar):
    res = bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                          json={'volumes': {str(EAGLE_RARE): 44, str(TITOS): 20}})
    assert res.status_code == 200

    rows = logs()
    assert len(rows) == 1, "one pour, one row"
    assert rows[0].drink_id == bar.drink_id
    assert rows[0].size_ml == 64, "what was asked for, both ingredients together"


def test_the_machine_is_told_which_drink_it_is_pouring(bar):
    """So its own log names the cocktail instead of "custom drink"."""
    bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                    json={'volumes': {str(EAGLE_RARE): 44}})

    assert len(bar.handed) == 1
    assert bar.handed[0] is not None
    assert bar.handed[0].name.name == 'Boulevardier'


def test_a_pour_that_never_happened_is_not_recorded(bar, monkeypatch):
    def refuse(drink_arg, recipe, fast=False):
        raise BartendroCantPourError("nope")

    monkeypatch.setattr(app.mixer, 'make_drink', refuse)
    res = bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                          json={'volumes': {str(EAGLE_RARE): 44}})

    assert res.status_code == 400
    assert logs() == [], "a drink that was refused was never poured"


def test_an_ingredient_nobody_has_is_refused_before_anything_is_recorded(bar):
    res = bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                          json={'volumes': {'5': 44}})   # Rye, not loaded

    assert res.status_code == 400
    assert bar.handed == []
    assert logs() == []


def test_the_mixer_keeps_no_record_of_its_own(bar, monkeypatch):
    """The invariant the other tests cannot see, because they stub the mixer.

    Handing the mixer a drink has to be safe. While it kept a log of its own,
    doing so counted the pour twice -- and the only thing standing between the
    history and that double count was every caller remembering to pass None.
    """
    from bartendro.mixer import Mixer

    monkeypatch.setattr(Mixer, 'do_event', lambda self, event: None)
    bot = Mixer.__new__(Mixer)
    bot.make_drink(db.session.get(Drink, bar.drink_id), {EAGLE_RARE: 44})

    assert logs() == [], "the endpoint writes the record, and it writes it once"


def test_what_left_the_bottles_is_written_down(bar):
    """The lines, not just the total. This is what the report reads."""
    bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                    json={'volumes': {str(EAGLE_RARE): 44, str(TITOS): 20}})

    pour, = logs()
    assert lines(pour) == {EAGLE_RARE: 44, TITOS: 20}
    assert pour.size_ml == 64


def test_a_pour_carries_the_name_it_was_poured_under(bar):
    bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                    json={'volumes': {str(EAGLE_RARE): 44}})

    assert logs()[0].drink_name == 'Boulevardier'


def test_renaming_a_recipe_does_not_rewrite_the_past(bar):
    bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                    json={'volumes': {str(EAGLE_RARE): 44}})

    db.session.get(Drink, bar.drink_id).name.name = 'Negroni'
    db.session.commit()

    assert logs()[0].drink_name == 'Boulevardier', "it was a Boulevardier that night"


def test_deleting_a_recipe_leaves_the_history_standing(bar):
    bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                    json={'volumes': {str(EAGLE_RARE): 44}})

    assert bar.client.delete('/ws/recipe/%d' % bar.drink_id).status_code == 200

    pour, = logs()
    assert pour.drink_name == 'Boulevardier'
    # Not a dangling id. SQLite does not act on ON DELETE without the pragma,
    # so the endpoint clears it by hand; left alone this pointed at a row that
    # was not there and the menu would link to nothing.
    assert pour.drink_id is None
    assert lines(pour) == {EAGLE_RARE: 44}


def test_a_shot_is_a_pour_with_no_recipe(bar, monkeypatch):
    monkeypatch.setattr(app.mixer, 'dispense_shot',
                        lambda dispenser, ml: None, raising=False)

    assert bar.client.post('/ws/shots/%d' % EAGLE_RARE).status_code == 200

    pour, = logs()
    assert pour.drink_id is None
    assert pour.drink_name == ''
    assert lines(pour) == {EAGLE_RARE: app.options.shot_size}


def test_a_custom_pour_is_recorded_too(bar):
    """Drink 0 is a mix nobody filed. It used to be poured and forgotten:
    the log had nowhere to put a drink with no id, so it wrote nothing."""
    res = bar.client.post('/ws/drink/0/pour',
                          json={'volumes': {str(EAGLE_RARE): 30, str(TITOS): 30}})
    assert res.status_code == 200

    pour, = logs()
    assert pour.drink_id is None
    assert lines(pour) == {EAGLE_RARE: 30, TITOS: 30}
    assert pour.size_ml == 60


def test_nobody_is_attributed_until_a_glass_is_swiped(bar):
    bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                    json={'volumes': {str(EAGLE_RARE): 44}})

    pour, = logs()
    assert pour.vessel_id is None and pour.user_id is None


# --- which pump it came out of ------------------------------------------------
#
# Written down rather than worked out later, for the reason the price and the
# strength beside it are: a bar may have two bottles of the same thing plumbed
# in, exactly one of them pours, and the choice was made inside the pour lock
# from levels read a moment earlier. See test_pour_selection.py for the
# choosing itself.

def pumps(pour):
    """Which dispenser each line came out of, as {ingredient_id: id or None}."""
    rows = db.session.query(PourIngredient).filter_by(pour_id=pour.id).all()
    return {r.ingredient_id: r.dispenser_id for r in rows}


def test_each_line_records_the_pump_that_served_it(bar):
    bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                    json={'volumes': {str(EAGLE_RARE): 44, str(TITOS): 20}})

    assert pumps(logs()[0]) == {EAGLE_RARE: 1, TITOS: 2}


def test_it_is_what_the_mixer_said_and_not_a_guess(bar):
    """The mixer's answer wins even when it is not the obvious one."""
    bar.served[EAGLE_RARE] = 2

    bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                    json={'volumes': {str(EAGLE_RARE): 44}})

    assert pumps(logs()[0]) == {EAGLE_RARE: 2}


def test_an_ingredient_no_pump_served_records_none(bar):
    """A garnish, or anything else the mixer skipped. Null, not a nearby pump."""
    bar.served.clear()

    bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                    json={'volumes': {str(EAGLE_RARE): 44}})

    assert pumps(logs()[0]) == {EAGLE_RARE: None}


def test_a_shot_records_its_pump_too(bar):
    def shot(dispenser, ml):
        return {TITOS: dispenser.id}

    app.mixer.dispense_shot = shot
    res = bar.client.post('/ws/shots/%d' % TITOS)
    assert res.status_code == 200, res.get_data(as_text=True)

    assert pumps(logs()[0]) == {TITOS: 2}


def test_guest_fallback_requires_current_explicit_acceptance(bar):
    res = bar.client.post('/ws/recipe/save', json={'name': 'Rye drink', 'available': True,
        'ingredients': [{'ingredient_id': 5, 'unit': 'ml', 'value': 30,
                         'choice': {'mode': 'any', 'guest_alternatives': [3]}}]})
    assert res.status_code == 200, res.text
    assert res.json['ingredients'][0]['poured_as']['ingredient_id'] == 3
    url = '/ws/drink/%s/pour' % res.json['id']
    for body in [{'volumes': {'5': 30}}, {'volumes': {'3': 30}},
                 {'volumes': {'5': 30}, 'accepted_substitutions': {'5': 11}},
                 {'volumes': {'3': 30}, 'accepted_substitutions': {'5': 3}}]:
        assert bar.client.post(url, json=body).status_code == 400
    assert not bar.handed
    body = {'volumes': {'5': 30}, 'accepted_substitutions': {'5': 3}}
    assert bar.client.post(url, json=body).status_code == 200
    assert lines(logs()[0]) == {3: 30}
    db.session.get(Dispenser, 1).ingredient_id = 5
    db.session.commit()
    assert bar.client.post(url, json=body).status_code == 400
    assert len(bar.handed) == 1


def test_guest_offer_never_walks_to_a_different_bottle(bar):
    # The bar has Eagle Rare under Whiskey, but only generic Whiskey is offered.
    res = bar.client.post('/ws/recipe/save', json={'name': 'Rye only', 'available': True,
        'ingredients': [{'ingredient_id': 5, 'unit': 'ml', 'value': 30,
                         'choice': {'mode': 'any', 'guest_alternatives': [1]}}]})
    assert not res.json['available']
