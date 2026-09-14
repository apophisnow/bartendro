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
        make_drink=lambda drink, recipe: poured.append(recipe)), raising=False)

    for spelling in ('Lemon Juice', 'Lemon', 'Lemon {Juice}'):
        assert tree.post('/ws/drink/0/pour',
                         json={'volumes': {spelling: 30}}).status_code == 200
    assert poured == [{11: 30}] * 3
