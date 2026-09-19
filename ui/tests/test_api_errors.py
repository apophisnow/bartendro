# -*- coding: utf-8 -*-
"""What a refusal looks like on the way out.

Everything under /ws is talked to by fetch and read as JSON, but a refusal used
to come back as werkzeug's HTML error page. The browser had nothing to do with
that but strip the tags, which glues the title, the heading and the sentence
together; and the sentence itself arrived quoted, because every Bartendro
exception's `__str__` returned `repr()` of its message. Between them, a bar
that could not pour was told:

    500 Internal Server Error Internal Server Error &#39;Bartendro is unable
    to pour drinks right now. Sorry.&#39;

Two bugs, one line of nonsense. Both are tested here, because the thing that
made them survive is that neither is visible from inside Python.
"""
from types import SimpleNamespace

import pytest

from bartendro import app, db
from bartendro.error import (BartendroBrokenError, BartendroBusyError,
                             BartendroCantPourError)
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient


BROKEN = "Bartendro is unable to pour drinks right now. Sorry."


EAGLE_RARE = 3


@pytest.fixture
def bar(tree, options, globals_stub, client):
    """One bottle on one pump, which is all it takes to be refused."""
    options.shot_size = 44
    ingredient = db.session.get(Ingredient, EAGLE_RARE)
    ingredient.abv = 40
    dispenser = Dispenser(ingredient)
    dispenser.id = 1
    dispenser.level_state = 1
    db.session.add(dispenser)
    db.session.commit()
    return client


# --- the sentence itself -----------------------------------------------------

def test_an_exception_says_its_message_rather_than_repr_of_it():
    """`repr` on a string adds quotes, and werkzeug escapes them. This is the
    whole of why an apostrophe reached the bar as `&#39;`."""
    assert str(BartendroBrokenError(BROKEN)) == BROKEN
    assert "'" not in str(BartendroBrokenError(BROKEN))


def test_every_kind_of_refusal_says_it_the_same_way():
    """There were five copies of that `__str__`, which is how one mistake
    managed to be in all of them."""
    for kind in (BartendroBrokenError, BartendroBusyError, BartendroCantPourError):
        assert str(kind("nope")) == "nope"


# --- and the shape it arrives in ---------------------------------------------

def test_a_refusal_under_ws_is_json(bar, monkeypatch):
    """The caller is fetch. It should not have to parse an HTML page to find
    out that the machine is broken."""
    def explode(dispenser, ml):
        raise BartendroBrokenError(BROKEN)

    monkeypatch.setattr(app, 'mixer', SimpleNamespace(dispense_shot=explode),
                        raising=False)

    res = bar.post('/ws/shots/3')
    assert res.status_code == 500
    assert res.mimetype == 'application/json'
    assert res.get_json()['message'] == BROKEN, "the sentence, on its own"
    assert res.get_json()['code'] == 500


def test_a_missing_endpoint_is_json_too(bar):
    res = bar.get('/ws/no-such-thing')
    assert res.status_code == 404
    assert res.mimetype == 'application/json'
    assert isinstance(res.get_json()['message'], str)


def test_nothing_of_the_page_is_left_in_the_message(bar, monkeypatch):
    """The three things that used to be glued onto the front of it."""
    monkeypatch.setattr(
        app, 'mixer',
        SimpleNamespace(dispense_shot=lambda d, ml: (_ for _ in ()).throw(
            BartendroBrokenError(BROKEN))),
        raising=False)

    said = bar.post('/ws/shots/3').get_json()['message']
    for leftover in ('<p>', '<h1>', '&#39;', 'Internal Server Error', '500'):
        assert leftover not in said


def test_a_person_with_a_browser_still_gets_a_page(bar):
    """Only /ws changes. Anything else is somebody who typed an address, and
    werkzeug's page is the right answer for them."""
    res = bar.get('/no-such-page')
    assert res.status_code == 404
    assert res.mimetype == 'text/html'
