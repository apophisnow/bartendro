# -*- coding: utf-8 -*-
"""A recipe line somebody pours themselves, through the editor and back.

`manual` on a stored line is the recipe's own instruction: the lemon goes in by
hand so it sits on top, whatever is plumbed in. Everything else the machine
reports about who delivers a line -- `role`, `dispensed`, the `manual` in the
payload -- is worked out from the bottles loaded tonight, and none of them can
be read back as the stored flag: a bottle nobody has loaded reports exactly
like a line the recipe asked a person to pour.

So the payload carries the written flag as well, and this is what guards it.
Without it the editor could only guess, and it guessed wrong in a way nothing
failed on: every recipe opened with every line showing as machine-poured, and
saving wrote that back over what the recipe said.
"""
import pytest

from bartendro import db
from bartendro.model.drink import Drink
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.ingredient import Ingredient

GIN, LEMON = 3, 10


@pytest.fixture
def bar(tree):
    """Gin on the only pump; the lemon is on the counter."""
    from bartendro.model.dispenser import Dispenser

    dispenser = Dispenser(db.session.get(Ingredient, GIN))
    dispenser.id = 1
    db.session.add(dispenser)
    db.session.commit()
    return tree


def save(client, lemon_by_hand, drink_id=0):
    body = {
        'id': drink_id,
        'name': 'Fortune Teller',
        'desc': '',
        'sugg_size': 98,
        'ingredients': [
            {'ingredient_id': GIN, 'value': 2, 'unit': 'oz'},
            {'ingredient_id': LEMON, 'value': 17, 'unit': 'ml', 'manual': lemon_by_hand},
        ],
    }
    res = client.post('/ws/recipe/save', json=body)
    assert res.status_code == 200, res.get_data(as_text=True)
    return res.get_json()['id']


def line_for(payload, ingredient_id):
    return next(i for i in payload['ingredients'] if i['ingredient_id'] == ingredient_id)


def reread(client, drink_id):
    res = client.get('/ws/drinks')
    assert res.status_code == 200, res.get_data(as_text=True)
    return next(d for d in res.get_json() if d['id'] == drink_id)


def test_a_by_hand_line_says_so_when_it_is_read_back(bar):
    drink = reread(bar, save(bar, lemon_by_hand=True))

    assert line_for(drink, LEMON)['by_hand'] is True
    assert line_for(drink, GIN)['by_hand'] is False


def test_turning_a_by_hand_line_back_into_a_pumped_one_sticks(bar):
    """What could not be done from the editor: the flag went in but never came
    back, so the control had nothing to show and the save nothing to change."""
    drink_id = save(bar, lemon_by_hand=True)
    assert db.session.query(DrinkIngredient).filter_by(
        drink_id=drink_id, ingredient_id=LEMON).one().manual == 1

    # The same recipe again, with the lemon handed back to the pumps.
    save(bar, lemon_by_hand=False, drink_id=drink_id)
    db.session.expire_all()

    assert db.session.query(Drink).count() == 1, "the edit should not fork the recipe"
    stored = db.session.query(DrinkIngredient).filter_by(
        drink_id=drink_id, ingredient_id=LEMON).one()
    assert stored.manual == 0
    assert line_for(reread(bar, drink_id), LEMON)['by_hand'] is False


def test_an_unloaded_bottle_is_not_reported_as_a_by_hand_line(bar):
    """The distinction the flag exists for. Nothing pours the lemon tonight, so
    every other field says a person must -- but the recipe never asked, and an
    editor that read those fields would start claiming it did."""
    drink = reread(bar, save(bar, lemon_by_hand=False))
    lemon = line_for(drink, LEMON)

    assert lemon['by_hand'] is False
    # The fields that cannot tell the two apart, pinned so it stays clear why
    # `by_hand` had to be added rather than derived from them.
    assert lemon['role'] == 'missing'
    assert lemon['manual'] is True
    assert lemon['dispensed'] is False
