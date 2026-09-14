# -*- coding: utf-8 -*-
"""What gets written down when a drink is poured.

There used to be two places that could write a DrinkLog -- the mixer, when it
was handed a drink, and the pour endpoint afterwards -- so the endpoints
passed None to the mixer to avoid being counted twice. That worked, at the
cost of the machine's own log recording every cocktail as an anonymous
"custom drink", and it left a trap: handing the mixer the drink to fix the
name would have quietly doubled every pour in the history.
"""
from types import SimpleNamespace

import pytest

from bartendro import app, db
from bartendro.error import BartendroCantPourError
from bartendro.model.dispenser import Dispenser
from bartendro.model.drink import Drink
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.drink_log import DrinkLog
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

    def make_drink(drink_arg, recipe):
        handed.append(drink_arg)

    monkeypatch.setattr(app, 'mixer',
                        SimpleNamespace(make_drink=make_drink), raising=False)
    return SimpleNamespace(client=client, drink_id=drink.id, handed=handed)


def logs():
    return db.session.query(DrinkLog).all()


def test_a_pour_is_recorded_once(bar):
    res = bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                          json={'volumes': {str(EAGLE_RARE): 44, str(TITOS): 20}})
    assert res.status_code == 200

    rows = logs()
    assert len(rows) == 1, "one pour, one row"
    assert rows[0].drink_id == bar.drink_id
    assert rows[0].size == 64, "what was asked for, both ingredients together"


def test_the_machine_is_told_which_drink_it_is_pouring(bar):
    """So its own log names the cocktail instead of "custom drink"."""
    bar.client.post('/ws/drink/%d/pour' % bar.drink_id,
                    json={'volumes': {str(EAGLE_RARE): 44}})

    assert len(bar.handed) == 1
    assert bar.handed[0] is not None
    assert bar.handed[0].name.name == 'Boulevardier'


def test_a_pour_that_never_happened_is_not_recorded(bar, monkeypatch):
    def refuse(drink_arg, recipe):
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

    Handing the mixer a drink has to be safe. While it kept its own DrinkLog,
    doing so counted the pour twice -- and the only thing standing between the
    history and that double count was every caller remembering to pass None.
    """
    from bartendro.mixer import Mixer

    monkeypatch.setattr(Mixer, 'do_event', lambda self, event: None)
    bot = Mixer.__new__(Mixer)
    bot.make_drink(db.session.get(Drink, bar.drink_id), {EAGLE_RARE: 44})

    assert logs() == [], "the endpoint writes the record, and it writes it once"
