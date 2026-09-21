# -*- coding: utf-8 -*-
"""Names that can be said in full or in brief."""
import pytest

from bartendro import naming


@pytest.mark.parametrize("stored,expected_full,expected_short", [
    ("Lemon {Juice}", "Lemon Juice", "Lemon"),
    ("Lime {Juice}", "Lime Juice", "Lime"),
    # No braces, nothing optional: the same either way.
    ("Simple Syrup", "Simple Syrup", "Simple Syrup"),
    ("Eagle Rare 10 Year", "Eagle Rare 10 Year", "Eagle Rare 10 Year"),
    # The optional part need not be at the end.
    ("{Fresh} Lime {Juice}", "Fresh Lime Juice", "Lime"),
    ("Angostura {Bitters}", "Angostura Bitters", "Angostura"),
    # Spacing is tidied rather than left doubled where a word was removed.
    ("Lemon  {Juice}", "Lemon Juice", "Lemon"),
    # All of it optional: a blank badge helps nobody.
    ("{Water}", "Water", "Water"),
    ("", "", ""),
    (None, "", ""),
])
def test_a_name_reads_both_ways(stored, expected_full, expected_short):
    assert naming.full(stored) == expected_full
    assert naming.short(stored) == expected_short


def test_only_names_with_braces_have_two_forms():
    assert naming.has_short_form("Lemon {Juice}") is True
    assert naming.has_short_form("Simple Syrup") is False


def test_an_unclosed_brace_is_not_swallowed():
    """Better a stray character than a name that silently loses its end."""
    assert naming.full("Lemon {Juice") == "Lemon Juice"
    assert naming.short("Lemon {Juice") == "Lemon Juice"


# --- through the endpoints -------------------------------------------------

def test_the_listing_gives_both_forms_and_the_stored_one(tree):
    from bartendro import db
    from bartendro.model.ingredient import Ingredient

    db.session.get(Ingredient, 11).name = 'Lemon {Juice}'
    db.session.commit()

    row = [i for i in tree.get('/ws/ingredients').get_json() if i['id'] == 11][0]
    assert row['name'] == 'Lemon Juice'
    assert row['short_name'] == 'Lemon'
    assert row['name_pattern'] == 'Lemon {Juice}', "the editor needs the braces back"


def test_no_brace_ever_reaches_a_client(tree, options, globals_stub):
    """Everywhere a name is sent, it is sent already worked out."""
    import json as _json
    from bartendro import db
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.drink import Drink
    from bartendro.model.drink_ingredient import DrinkIngredient
    from bartendro.model.drink_name import DrinkName
    from bartendro.model.ingredient import Ingredient
    from bartendro.model.units import UNIT_ML

    db.session.get(Ingredient, 11).name = 'Lemon {Juice}'
    dispenser = Dispenser(db.session.get(Ingredient, 11))
    dispenser.id = 1
    dispenser.level_state = 1
    db.session.add(dispenser)

    drink = Drink()
    drink.name = DrinkName('Sour', 'sour')
    drink.desc = ''
    drink.available = True
    drink.popular = False
    db.session.add(drink)
    db.session.flush()
    db.session.add(DrinkIngredient(drink=drink, ingredient=db.session.get(Ingredient, 11),
                                   value=30, unit=UNIT_ML))
    db.session.commit()

    for path in ('/ws/drinks', '/ws/dispensers'):
        body = tree.get(path).get_data(as_text=True)
        assert '{' not in _json.dumps(_json.loads(body)).replace('{"', '').replace('{}', ''), path

    line = tree.get('/ws/drinks').get_json()[0]['ingredients'][0]
    assert (line['name'], line['short_name']) == ('Lemon Juice', 'Lemon')
    assert tree.get('/ws/dispensers').get_json()[0]['ingredient_name'] == 'Lemon Juice'


def test_a_client_can_still_pour_by_the_readable_name(tree, options, globals_stub, monkeypatch):
    """Older callers send names, and they send the one they were shown."""
    from types import SimpleNamespace
    from bartendro import app, db
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.ingredient import Ingredient

    db.session.get(Ingredient, 11).name = 'Lemon {Juice}'
    dispenser = Dispenser(db.session.get(Ingredient, 11))
    dispenser.id = 1
    dispenser.level_state = 1
    db.session.add(dispenser)
    db.session.commit()

    poured = []
    monkeypatch.setattr(app, 'mixer', SimpleNamespace(
        make_drink=lambda drink, recipe, fast=False: poured.append(recipe)),
        raising=False)

    for spelling in ('Lemon Juice', 'Lemon', 'Lemon {Juice}'):
        assert tree.post('/ws/drink/0/pour',
                         json={'volumes': {spelling: 30}}).status_code == 200
    assert poured == [{11: 30}] * 3


# --- braces never leave the server ------------------------------------------
#
# The rule this module exists for, checked against what the endpoints actually
# send rather than against the functions in isolation. It had been broken in
# two places for as long as both had existed: the report read the stored name
# straight out of SQL, and the pour history read it straight off the row, so
# "Lemon {Juice}" reached the orders list, the reports page and -- once those
# fed a dashboard -- a screen on a wall.
#
# Checked by walking the response rather than by asserting on chosen fields,
# so an endpoint added later is covered by a test nobody has to remember to
# extend. `name_pattern` is the one deliberate exception: it is the stored
# form, and the ingredient editor is what it is for.

import json
import time

import pytest

from bartendro import app, db
from bartendro.model.dispenser import Dispenser
from bartendro.model.drink import Drink
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.drink_name import DrinkName
from bartendro.model.ingredient import Ingredient
from bartendro.model.pour import Pour, PourIngredient
from bartendro.model.user import User, ROLE_ADMIN

#: The fields that carry a name somebody reads. `name_pattern` is absent on
#: purpose -- see above.
READABLE = {'name', 'short_name', 'ingredient_name', 'drink_name'}


def braces_in(node, path='body'):
    """Every readable name in a payload that still carries a brace."""
    found = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key in READABLE and isinstance(value, str) and ('{' in value or '}' in value):
                found.append('%s.%s = %r' % (path, key, value))
            found.extend(braces_in(value, '%s.%s' % (path, key)))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            found.extend(braces_in(value, '%s[%d]' % (path, i)))
    return found


@pytest.fixture
def braced(client, options, globals_stub):
    """A bar whose ingredients are named the way the editor lets them be."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False
    now = int(time.time())

    lemon = Ingredient(name='Lemon {Juice}', desc='')
    lemon.id = 1
    gin = Ingredient(name='Plymouth {Gin}', desc='', abv=40)
    gin.id = 2
    db.session.add_all([lemon, gin])
    db.session.flush()

    disp = Dispenser(gin)
    disp.id = 1
    db.session.add(disp)

    drink = Drink()
    drink.name = DrinkName('Gimlet', 'Gimlet')
    drink.desc = ''
    drink.available = True
    drink.popular = False
    db.session.add(drink)
    db.session.flush()
    db.session.add(DrinkIngredient(drink=drink, ingredient=gin, value=2))
    db.session.add(DrinkIngredient(drink=drink, ingredient=lemon, value=1))

    admin = User('karl', ROLE_ADMIN, now)
    admin.set_password('boozemeup')
    db.session.add(admin)
    db.session.flush()

    pour = Pour(time=now - 600, drink_id=drink.id, drink_name='Gimlet',
                size_ml=90, user_id=admin.id)
    db.session.add(pour)
    db.session.flush()
    db.session.add(PourIngredient(pour_id=pour.id, ingredient_id=1, ml=30))
    db.session.add(PourIngredient(pour_id=pour.id, ingredient_id=2, ml=60))
    db.session.commit()

    client.post('/ws/session', json={'name': 'karl', 'password': 'boozemeup'})
    yield client
    app.config['LOGIN_DISABLED'] = was_disabled


@pytest.mark.parametrize('url', [
    '/ws/pours',
    '/ws/pours/me',
    '/ws/reports/pours?hours=24',
    '/ws/dashboard?hours=24',
    '/ws/ingredients',
    '/ws/drinks',
    '/ws/dispensers',
    '/ws/trending',
])
def test_no_readable_name_carries_a_brace(braced, url):
    res = braced.get(url)
    assert res.status_code == 200, url
    leaks = braces_in(res.get_json())
    assert leaks == [], '%s leaked: %s' % (url, leaks)


def test_the_editor_still_gets_the_stored_form(braced):
    """The one place braces are meant to appear, so the rule above is a rule
    and not just "strip every brace on the way out"."""
    rows = {i['name']: i for i in braced.get('/ws/ingredients').get_json()}
    assert rows['Lemon Juice']['name_pattern'] == 'Lemon {Juice}'
    assert rows['Lemon Juice']['short_name'] == 'Lemon'


def test_the_dashboard_names_the_bottle_in_full(braced):
    """What the wall actually shows, named rather than inferred from the
    sweep above -- this is the screen the braces were noticed on."""
    body = braced.get('/ws/reports/pours?hours=24').get_json()
    assert 'Lemon Juice' in [i['name'] for i in body['top_ingredients']]
