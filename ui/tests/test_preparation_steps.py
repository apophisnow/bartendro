# -*- coding: utf-8 -*-
"""Where the machine's pour sits in a recipe's method.

A recipe is a procedure and the pour is one step in it. `steps_before_pour`
counts the steps above it: those are preparation -- a shaker under the spout,
ice in it, the egg white in with the ice -- and the rest are finishing.

Before this, every step was implicitly after the pour, so a recipe that begins
with preparation could not be written down truthfully. It got written in the
wrong order to compensate, or as instructions that arrive after the moment they
were about: put a shaker under the spout, offered to somebody already holding a
full glass.

The arithmetic here is the part worth guarding. The browser counts against the
list it sent and the machine stores a list with the blank lines taken out, so
the two numberings are not the same one -- and a marker off by one is a step
somebody wrote as preparation arriving after the drink was made, silently, for
as long as the recipe lasts.
"""
import pytest

from bartendro.model.drink import Drink


@pytest.fixture
def bar(tree):
    """Somewhere to put a recipe: the ingredient tree, on a pump."""
    from bartendro import db
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.ingredient import Ingredient

    dispenser = Dispenser(db.session.get(Ingredient, 3))
    dispenser.id = 1
    db.session.add(dispenser)
    db.session.commit()
    return tree


def save(client, **over):
    """Save a recipe, and hand back what the machine stored."""
    from bartendro import db

    body = {
        'name': 'Daiquiri',
        'desc': '',
        'sugg_size': 120,
        'ingredients': [{'ingredient_id': 3, 'value': 2, 'unit': 'parts'}],
    }
    body.update(over)

    res = client.post('/ws/recipe/save', json=body)
    assert res.status_code == 200, res.get_data(as_text=True)

    db.session.expire_all()
    drink = db.session.query(Drink).filter(Drink.id == res.get_json()['id']).one()
    return drink


def texts(drink):
    return [s.text for s in sorted(drink.steps, key=lambda s: s.seq)]


def test_a_recipe_pours_first_unless_it_says_otherwise(bar):
    """What every recipe written before this column meant."""
    drink = save(bar, steps=[{'text': 'Stir'}])

    assert drink.steps_before_pour == 0


def test_the_marker_is_stored_where_it_was_put(bar):
    drink = save(bar, steps=[{'text': 'Shaker under the spout'},
                             {'text': 'Fill it with ice'},
                             {'text': 'Shake'},
                             {'text': 'Strain'}],
                 steps_before_pour=2)

    assert drink.steps_before_pour == 2
    assert texts(drink)[:2] == ['Shaker under the spout', 'Fill it with ice']


def test_a_blank_line_above_the_marker_does_not_move_it(bar):
    """The trap, and the reason this file exists.

    Blank steps are dropped on the way in, so a marker sitting after three
    lines of a draft whose second line was empty belongs after two stored
    steps. Storing the three would put "shake" -- written as preparation --
    after the machine had already poured.
    """
    drink = save(bar, steps=[{'text': 'Shaker under the spout'},
                             {'text': '   '},
                             {'text': 'Fill it with ice'},
                             {'text': 'Shake'}],
                 steps_before_pour=3)

    assert texts(drink) == ['Shaker under the spout', 'Fill it with ice', 'Shake']
    assert drink.steps_before_pour == 2


def test_a_blank_line_below_the_marker_leaves_it_alone(bar):
    """The other half: only the blanks above it count."""
    drink = save(bar, steps=[{'text': 'Shaker under the spout'},
                             {'text': 'Shake'},
                             {'text': ''},
                             {'text': 'Strain'}],
                 steps_before_pour=1)

    assert drink.steps_before_pour == 1


def test_the_pour_can_come_last(bar):
    """"Build in the glass over ice": the method is all setup.

    A shape the model could not say at all before, because every step was
    after the pour.
    """
    drink = save(bar, steps=[{'text': 'Fill the glass with ice'},
                             {'text': 'Add a twist'}],
                 steps_before_pour=2)

    assert drink.steps_before_pour == 2


def test_a_marker_past_the_end_lands_at_the_end(bar):
    """Counting what survived cannot exceed what was stored.

    Nothing in the browser should send this, which is the reason to be sure:
    the clamp is the difference between a strange recipe and one whose method
    splits off the end of its own list.
    """
    drink = save(bar, steps=[{'text': 'Stir'}], steps_before_pour=9)

    assert drink.steps_before_pour == 1


def test_a_recipe_with_no_method_pours_first(bar):
    drink = save(bar, steps=[], steps_before_pour=4)

    assert drink.steps_before_pour == 0


def test_the_menu_says_where_the_pour_comes(bar):
    """The customer screen splits the method on this, so it has to arrive."""
    save(bar, steps=[{'text': 'Shaker under the spout'}, {'text': 'Shake'}],
         steps_before_pour=1)

    drinks = bar.get('/ws/drinks').get_json()

    assert [d['steps_before_pour'] for d in drinks] == [1]


# --- what the marker must not change -----------------------------------------

def test_a_line_keeps_the_step_it_was_attached_to(bar):
    """Steps are renumbered past the blanks, and lines point at them by place.

    Both used the position in the list the browser sent, against a list with
    the blanks taken out -- so a line attached to the last step of a draft with
    an empty line in it landed on whatever was in that slot afterwards, or on
    nothing at all.
    """
    drink = save(bar, steps=[{'text': ''}, {'text': 'Shake'}],
                 ingredients=[{'ingredient_id': 3, 'value': 2, 'unit': 'parts',
                               'step': 1, 'manual': True}])

    line = drink.ingredients[0]

    assert texts(drink) == ['Shake']
    assert line.step is not None and line.step.text == 'Shake'


def test_the_steps_are_numbered_without_gaps(bar):
    """`seq` counted draft positions, so a blank line left a hole in it.

    Ordering survived that. Nothing else did: no two of the three numberings
    in play agreed, which is what let the marker and the lines drift apart.
    """
    drink = save(bar, steps=[{'text': 'One'}, {'text': '  '}, {'text': 'Two'}])

    assert [s.seq for s in sorted(drink.steps, key=lambda s: s.seq)] == [1, 2]
