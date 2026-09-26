# -*- coding: utf-8 -*-
"""A pump with nothing on it is asked to pour.

An empty pump carries `ingredient_id` 0 -- the sentinel `loaded_with` writes,
the column being `nullable=False` -- and there is no ingredient row 0, so
`dispenser.ingredient` is None. The mixer built its recipe out of
`dispenser.ingredient.id` without asking, so a test dispense on a bare pump was
an AttributeError: a 500 and a traceback in the log.

Testing a bare pump is not a mistake to be refused, it is what the button is
for. Nothing on the machine says which tube in the chain is pump 6; running a
measured splash through it and watching which one moves is how you find out,
and that is done *before* the bottle goes on. So the test runs and the shot
does not: a shot is a drink, and there is nothing to pour.
"""
import pytest
from types import SimpleNamespace

from bartendro import app, db
from bartendro.error import BartendroCantPourError
from bartendro.mixer import Mixer, Recipe
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient
from bartendro.view.ws.pump import loaded_with

EAGLE_RARE = 3
LOADED, BARE = 1, 2


def bare_mixer(driver=None):
    """A mixer with nothing behind it but what a test hands it."""
    bot = Mixer.__new__(Mixer)
    bot.driver = driver
    return bot


@pytest.fixture
def pumps(tree, options, globals_stub, client):
    """Pump 1 holds a bottle; pump 2 holds nothing, as a bare chain does."""
    loaded = Dispenser(db.session.get(Ingredient, EAGLE_RARE))
    loaded.id = LOADED
    empty = Dispenser(db.session.get(Ingredient, EAGLE_RARE))
    empty.id = BARE
    db.session.add_all([loaded, empty])
    db.session.commit()

    # Emptied by the one function allowed to say what a pump holds, rather
    # than by writing the sentinel here. Setting `ingredient_id` on a freshly
    # constructed Dispenser does not stick: `__init__` assigns the
    # relationship, and a pending relationship wins over the column at flush.
    # So a hand-written 0 produced a pump that still held its bottle, and the
    # test passed against the bug.
    loaded_with(empty, None)
    db.session.commit()
    db.session.expire(empty)
    return client


def test_a_bare_pump_can_still_be_tested(pumps, monkeypatch):
    """The whole point of the button: find out which tube is pump 2 before
    deciding what goes on it."""
    monkeypatch.setattr(Mixer, 'do_event', lambda self, event: None)
    bot = bare_mixer()

    bot.dispense_ml(db.session.get(Dispenser, BARE), 20)

    # Keyed on the sentinel the pump carries, not on an ingredient that is
    # not there -- and pointed at the pump that was pressed.
    assert bot.recipe.data == {0: 20}
    assert bot.recipe.ingredient is None
    assert bot.recipe.dispenser.id == BARE


def test_testing_a_bare_pump_runs_that_pump_and_no_other(pumps):
    """Past the recipe and into the state that turns a motor."""
    started = []
    driver = SimpleNamespace(
        has_dispenser=lambda index: True,
        led_dispense=lambda: None,
    )
    bot = bare_mixer(driver)
    bot.recipe = Recipe()
    bot.recipe.data = {0: 20}
    bot.recipe.dispenser = db.session.get(Dispenser, BARE)
    bot._dispense_recipe = lambda recipe: started.append(recipe)

    bot._state_test_dispense()

    # Position in the chain, counted from zero: pump 2 is the second.
    assert started == [{1: 20}]
    assert bot.recipe.served_by == {0: BARE}


def test_a_loaded_pump_is_tested_against_its_own_bottle(pumps, monkeypatch):
    """Guarding the wrong thing would key every test on the sentinel."""
    monkeypatch.setattr(Mixer, 'do_event', lambda self, event: None)
    bot = bare_mixer()

    bot.dispense_ml(db.session.get(Dispenser, LOADED), 20)

    assert bot.recipe.data == {EAGLE_RARE: 20}
    assert bot.recipe.ingredient.id == EAGLE_RARE


def test_a_shot_from_a_bare_pump_is_refused(pumps):
    """A test is a diagnostic; a shot is a drink. There is nothing to pour,
    and nothing to write in the log against it."""
    with pytest.raises(BartendroCantPourError) as refusal:
        bare_mixer().dispense_shot(db.session.get(Dispenser, BARE), 44)

    assert "dispenser %d" % BARE in str(refusal.value)


def test_the_test_button_on_a_bare_pump_answers_200(pumps, monkeypatch):
    """What the bar actually pressed, end to end: it used to be a 500."""
    monkeypatch.setattr(Mixer, 'do_event', lambda self, event: None)
    monkeypatch.setattr(app, 'mixer', bare_mixer(), raising=False)

    res = pumps.post('/ws/dispenser/%d/test' % BARE)

    assert res.status_code == 200, res.get_data(as_text=True)
    assert res.get_json()['ok'] is True


def test_a_shot_of_nothing_is_not_a_shot_from_the_bare_pump(pumps, monkeypatch):
    """0 is the empty sentinel, so it must not be looked up as an ingredient:
    asking for it found the first bare pump and read it as a bottle."""
    monkeypatch.setattr(app, 'mixer', bare_mixer(), raising=False)

    res = pumps.post('/ws/shots/0')

    assert res.status_code == 200, res.get_data(as_text=True)
    assert res.get_json()['ok'] is False
