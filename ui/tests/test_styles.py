# -*- coding: utf-8 -*-
"""Menu sections, and where a drink sits in one."""
import pytest

from bartendro import db
from bartendro.model.drink import Drink
from bartendro.model.drink_name import DrinkName
from bartendro.model.drink_style import DrinkStyle


@pytest.fixture
def menu(tree, options, globals_stub, client):
    def drink(name, style_id=None, order=0):
        d = Drink()
        d.name = DrinkName(name, name.lower())
        d.desc = ''
        d.available = True
        d.popular = False
        d.style_id = style_id
        d.sort_order = order
        db.session.add(d)
        return d

    classics = DrinkStyle('Classics', 0)
    tiki = DrinkStyle('Tiki', 1)
    db.session.add_all([classics, tiki])
    db.session.flush()

    drink('Negroni', classics.id, 1)
    drink('Martini', classics.id, 0)
    drink('Mai Tai', tiki.id, 0)
    drink('Something New')
    db.session.commit()
    return client


def names(client, path='/ws/drinks'):
    return [d['name'] for d in client.get(path).get_json()]


def test_the_menu_reads_in_the_order_it_was_arranged(menu):
    # Sections in their own order, drinks in theirs, and the unfiled one last
    # rather than alphabetically among the others.
    assert names(menu) == ['Martini', 'Negroni', 'Mai Tai', 'Something New']


def test_reordering_a_section_reorders_the_menu(menu):
    styles = menu.get('/ws/styles').get_json()
    flipped = [dict(s, sort_order=1 - s['sort_order']) for s in styles]
    assert menu.post('/ws/styles/save', json=flipped).status_code == 200
    assert names(menu) == ['Mai Tai', 'Martini', 'Negroni', 'Something New']


def test_a_style_reports_how_many_drinks_it_holds(menu):
    counts = {s['name']: s['drinks'] for s in menu.get('/ws/styles').get_json()}
    assert counts == {'Classics': 2, 'Tiki': 1}


def test_dragging_a_drink_into_a_section_moves_it(menu):
    tiki = next(s for s in menu.get('/ws/styles').get_json() if s['name'] == 'Tiki')
    negroni = next(d for d in menu.get('/ws/drinks').get_json() if d['name'] == 'Negroni')

    mai_tai = next(d for d in menu.get('/ws/drinks').get_json() if d['name'] == 'Mai Tai')

    # The whole destination group travels, which is what a drag produces:
    # dropping Negroni above Mai Tai renumbers both, and sending only the row
    # that moved would leave them tied and ordered by name instead.
    res = menu.post('/ws/recipes/arrange', json=[
        {'id': negroni['id'], 'style_id': tiki['id'], 'sort_order': 0},
        {'id': mai_tai['id'], 'style_id': tiki['id'], 'sort_order': 1},
    ])
    assert res.status_code == 200
    assert names(menu) == ['Martini', 'Negroni', 'Mai Tai', 'Something New']


def test_a_drink_can_be_dragged_out_of_every_section(menu):
    martini = next(d for d in menu.get('/ws/drinks').get_json() if d['name'] == 'Martini')
    menu.post('/ws/recipes/arrange', json=[{'id': martini['id'], 'style_id': 0, 'sort_order': 0}])
    assert names(menu)[-2:] == ['Martini', 'Something New']


def test_deleting_a_section_keeps_its_drinks(menu):
    """A heading is not a folder. Removing it must not take the drinks."""
    classics = next(s for s in menu.get('/ws/styles').get_json() if s['name'] == 'Classics')
    res = menu.delete('/ws/styles/%d' % classics['id'])
    assert res.status_code == 200
    assert res.get_json() == {'unfiled': 2}
    assert sorted(names(menu)) == ['Mai Tai', 'Martini', 'Negroni', 'Something New']


def test_two_sections_cannot_share_a_name(menu):
    res = menu.post('/ws/styles/save', json=[{'id': 0, 'name': 'Tiki'}, {'id': 0, 'name': 'tiki'}])
    assert res.status_code == 400
    assert 'cannot both be called' in res.get_data(as_text=True)


def test_a_section_needs_a_name(menu):
    assert menu.post('/ws/styles/save', json=[{'id': 0, 'name': '  '}]).status_code == 400


def test_saving_a_recipe_by_style_name_finds_the_existing_section(menu):
    """Whatever the capitalisation -- that is what rows replaced."""
    before = len(menu.get('/ws/styles').get_json())
    res = menu.post('/ws/recipe/save', json={
        'name': 'Boulevardier', 'desc': '', 'style': 'classics',
        'available': True, 'sugg_size': 90, 'ingredients': [], 'steps': [],
    })
    assert res.status_code == 200
    assert len(menu.get('/ws/styles').get_json()) == before, "no second Classics"


def test_an_unknown_style_name_makes_a_new_section_at_the_end(menu):
    menu.post('/ws/recipe/save', json={
        'name': 'Zombie', 'desc': '', 'style': 'Lost Recipes',
        'available': True, 'sugg_size': 90, 'ingredients': [], 'steps': [],
    })
    styles = menu.get('/ws/styles').get_json()
    assert styles[-1]['name'] == 'Lost Recipes'


def test_arranging_refuses_a_section_that_does_not_exist(menu):
    drink_id = menu.get('/ws/drinks').get_json()[0]['id']
    res = menu.post('/ws/recipes/arrange', json=[{'id': drink_id, 'style_id': 9999}])
    assert res.status_code == 400
