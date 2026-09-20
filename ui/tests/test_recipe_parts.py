# -*- coding: utf-8 -*-
"""What takes a share of a drink, and what does not.

Parts are a ratio between the liquids a drink is built from: the spirit, the
syrup, the juice. Anything given a share of them is being described as a
fraction of the glass.

A garnish is not one of those. TYPE_GARNISH "contributes nothing to the drink
but the look and smell of it", so a part spent on one is a part the pumps do
not pour.

Found on a real recipe. A Luxardo cherry written as one part of a thirty-part
whiskey sour held four of the drink's hundred and twenty millilitres: the
machine built a hundred and twelve, and the card offered the guest "4 ml
Luxardo Cherry", which is not a thing anybody can do.
"""
import pytest


@pytest.fixture
def sour(client):
    """A recipe in parts with a garnish written as one of them."""
    from bartendro import db
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.drink import Drink
    from bartendro.model.drink_ingredient import DrinkIngredient
    from bartendro.model.ingredient import Ingredient, TYPE_ALCOHOL, TYPE_GARNISH, TYPE_MIXER

    def ingredient(id, name, type_):
        row = Ingredient(name=name, desc='')
        row.id = id
        row.type = type_
        row.external = (type_ == TYPE_GARNISH)
        db.session.add(row)
        return row

    whiskey = ingredient(1, 'Whiskey', TYPE_ALCOHOL)
    syrup = ingredient(2, 'Simple Syrup', TYPE_MIXER)
    cherry = ingredient(3, 'Luxardo Cherry', TYPE_GARNISH)
    # A mixer by type and never plumbed in: the case a garnish rule alone
    # cannot reach, and the one that was costing the drink four millilitres.
    egg = ingredient(4, 'Egg White', TYPE_MIXER)
    egg.external = True
    db.session.flush()

    drink = Drink(desc='')
    drink.name.name = 'Real Whiskey Sour'
    drink.sugg_size = 120
    db.session.add(drink)
    db.session.flush()

    for row, parts in ((whiskey, 2.0), (syrup, 1.0), (cherry, 1.0), (egg, 1.0)):
        db.session.add(DrinkIngredient(drink=drink, ingredient=row, value=parts))

    pump = Dispenser(whiskey)
    pump.id = 1
    db.session.add(pump)
    pump = Dispenser(syrup)
    pump.id = 2
    db.session.add(pump)
    db.session.commit()

    return client


def lines(client):
    drinks = client.get('/ws/drinks').get_json()
    return {i['name']: i for i in drinks[0]['ingredients']}


def test_a_garnish_takes_no_share_of_the_parts(sour):
    """Three parts of liquid, not four. The drink is its whole serving size."""
    got = lines(sour)

    assert got['Whiskey']['ml'] == 80
    assert got['Simple Syrup']['ml'] == 40


def test_a_garnish_is_not_offered_as_millilitres(sour):
    """There is no amount of cherry. Saying one invites somebody to measure it."""
    assert lines(sour)['Luxardo Cherry']['ml'] is None


def test_a_garnish_is_still_a_line_of_the_recipe(sour):
    """Excluded from the arithmetic, not from the drink."""
    got = lines(sour)

    assert got['Luxardo Cherry']['value'] == 1
    assert got['Luxardo Cherry']['role'] == 'hand'


def test_something_never_plumbed_in_takes_no_share_either(sour):
    """The egg white: a mixer by type, so no garnish rule reaches it.

    `external` is the ingredient's own "on the bar, not plumbed in" -- a fact
    about the thing rather than about tonight's plumbing, so a recipe's
    proportions do not shift when somebody loads a bottle.
    """
    assert lines(sour)['Egg White']['ml'] is None


def test_the_pumps_pour_the_whole_serving(sour):
    """Which is the point of all of it: 2:1 over 120 ml, and nothing missing."""
    got = lines(sour)
    poured = sum(i['ml'] for i in got.values() if i['role'] == 'machine')

    assert poured == 120


# --- the order a recipe is written in ----------------------------------------

def test_the_order_ingredients_are_written_in_is_the_order_they_come_back(client):
    """What the editor's drag handles move, and the drink page reads.

    Nothing about pouring depends on it -- the pumps are told what to pour, not
    in what order -- so this is entirely about how a recipe reads. Which is why
    it is worth a test: nothing else would notice it going wrong.
    """
    from bartendro import db
    from bartendro.model.drink import Drink
    from bartendro.model.ingredient import Ingredient

    for id, name in ((1, 'Whiskey'), (2, 'Syrup'), (3, 'Lemon')):
        row = Ingredient(name=name, desc='')
        row.id = id
        db.session.add(row)
    db.session.commit()

    def save(order):
        res = client.post('/ws/recipe/save', json={
            'id': 0 if order[0] == 1 else 1,
            'name': 'Sour', 'desc': '', 'sugg_size': 120,
            'ingredients': [{'ingredient_id': i, 'value': 1, 'unit': 'parts'}
                            for i in order],
        })
        assert res.status_code == 200, res.get_data(as_text=True)
        db.session.expire_all()
        drink = db.session.get(Drink, res.get_json()['id'])
        return [line.ingredient.name for line in drink.ingredients]

    assert save([1, 2, 3]) == ['Whiskey', 'Syrup', 'Lemon']
    # Dragged about, saved again, and read back the way it now reads.
    assert save([3, 1, 2]) == ['Lemon', 'Whiskey', 'Syrup']
