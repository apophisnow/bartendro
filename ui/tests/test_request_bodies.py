# -*- coding: utf-8 -*-
"""What the endpoints accept, and what they do with what is left out.

The bodies are declared in bartendro/schema.py and validated before a view
runs, so these are tests of the contract rather than of any one handler: a
shape that is wrong is refused with a 422 naming the field, a value arrives
typed however it was written down, and a key that was not sent leaves the
stored one alone.
"""

import pytest

from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient
from bartendro.model.option import Option


@pytest.fixture
def stocked(tree):
    """Three dispensers holding Eagle Rare, Tito's and nothing much."""
    from bartendro import db

    for number, ingredient_id in ((1, 3), (2, 11), (3, 4)):
        dispenser = Dispenser(db.session.get(Ingredient, ingredient_id))
        dispenser.id = number
        db.session.add(dispenser)
    db.session.commit()
    return tree


def fresh(model, id):
    from bartendro import db

    db.session.expire_all()
    return db.session.get(model, id)


# --- a body that is not the shape the contract describes ---------------------

def test_a_missing_required_field_is_refused_by_name(tree):
    res = tree.post('/ws/recipe/save', json={'desc': 'no name'})
    assert res.status_code == 422
    # Not just a refusal: the body says which field, so a caller that is not
    # generated from this contract can be fixed without reading the view.
    assert any('name' in problem['loc'] for problem in res.get_json())


def test_a_field_of_the_wrong_type_is_refused(tree):
    assert tree.post('/ws/ingredients/save',
                     json={'id': 13, 'abv': 'quite strong'}).status_code == 422


def test_an_unknown_option_is_refused_rather_than_written(client, options):
    # This used to add a row to the options table that nothing would ever read
    # again, so a typo was a setting that silently did nothing forever.
    res = client.post('/ws/options',
                      json={'options': {'drnik_size': 200}, 'logout': False})
    assert res.status_code == 422
    assert Option.query.filter_by(key='drnik_size').first() is None


def test_a_mode_outside_the_two_is_refused(client, options):
    assert client.post('/ws/network', json={'mode': 'carrier pigeon'}).status_code == 422


# --- values arrive typed -----------------------------------------------------

def test_a_number_written_as_text_reaches_the_machine_as_a_number(client, options):
    assert client.post('/ws/options',
                       json={'options': {'drink_size': '200'}, 'logout': False}).status_code == 200
    # The column is text, so what is stored is always text -- but the model
    # converted on the way in, which is what app.options and the next reader of
    # the table both get.
    assert Option.query.filter_by(key='drink_size').first().value == '200'
    assert options.drink_size == 200


def test_saving_a_flag_that_has_not_changed_writes_nothing(client, options):
    """The point of writing a flag as 1/0: the card is not written for nothing.

    A live-updating settings screen saves on every change, and a switch that is
    already on is a save that should reach the SD card as no statement at all.
    The column is text and SQLAlchemy reads a stored bool back as "1", so an
    incoming True compared as itself never matched what was already there and
    every save of a switch rewrote the row.
    """
    from sqlalchemy import event

    from bartendro import db

    save = {'options': {'metric': True}, 'logout': False}
    client.post('/ws/options', json=save)

    updates = []

    def watch(conn, cursor, statement, params, context, executemany):
        if statement.lstrip().upper().startswith('UPDATE OPTION'):
            updates.append(statement)

    event.listen(db.engine, 'before_cursor_execute', watch)
    try:
        client.post('/ws/options', json=save)
    finally:
        event.remove(db.engine, 'before_cursor_execute', watch)

    assert updates == []


# --- a key that was not sent -------------------------------------------------

def test_an_option_that_was_not_sent_is_left_alone(client, options):
    from bartendro import db

    db.session.add(Option('taster_size', 40))
    db.session.commit()

    client.post('/ws/options', json={'options': {'drink_size': 200}, 'logout': False})
    assert Option.query.filter_by(key='taster_size').first().value == '40'


def test_a_bottle_keeps_the_size_a_load_did_not_mention(stocked):
    """`capacity_ml` defaults to 0, so a load that does not mention it would
    unmeasure the bottle if the view read the value rather than asking which
    fields were actually sent -- and an unmeasured bottle stops counting.

    `ingredient_id` is deliberately not like this. Loading a pump is a whole
    statement about what is on it rather than a patch to one, so 0 there means
    the pump is empty and is the only way to say so.
    """
    from bartendro.model.vessel import Vessel

    stocked.post('/ws/dispenser/1/load',
                 json={'ingredient_id': 11, 'capacity_ml': 750})
    before = fresh(Dispenser, 1).vessel_id
    assert fresh(Vessel, before).capacity_ml == 750

    assert stocked.post('/ws/dispenser/1/load',
                        json={'ingredient_id': 11}).status_code == 200
    assert fresh(Vessel, before).capacity_ml == 750


def test_a_rank_of_zero_is_a_rank_and_not_a_silence(tree):
    from bartendro import db

    db.session.get(Ingredient, 3).substitute_rank = 5
    db.session.commit()

    assert tree.post('/ws/ingredients/bulk',
                     json=[{'id': 3, 'substitute_rank': 0}]).status_code == 200
    assert fresh(Ingredient, 3).substitute_rank == 0


# --- an empty array is a body, not a missing one -----------------------------

def test_an_empty_list_reaches_the_view(tree):
    # spectree hands its validator `request.get_json(silent=True) or {}`, and
    # `[]` is falsy -- so without schema.ArrayBody an empty list arrives as an
    # empty object and is refused as the wrong type. It means something at
    # every endpoint that takes one.
    assert tree.post('/ws/ingredients/%d/components' % 3, json=[]).status_code == 200
    assert tree.post('/ws/ingredients/bulk', json=[]).status_code == 200
    assert tree.post('/ws/recipes/arrange', json=[]).status_code == 200


# --- a body that may be left off entirely ------------------------------------

def test_a_body_of_defaults_may_be_left_off(stocked):
    # Every field has a default, so no body at all is a valid request. The
    # answer is a refusal in words -- there is nowhere to send a test message
    # to -- and a refusal in words is a 200.
    assert stocked.post('/ws/email/test').status_code == 200
