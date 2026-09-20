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


# --- the two sections nobody made -------------------------------------------
#
# Popular is whatever has been poured most lately and Other is whatever nobody
# filed, so neither is a row. They are still headings on the same menu, so they
# take a place in the same running order -- which is what lets a bar put a
# section it made above Popular, and is the whole of how a Featured section
# happens without anybody writing one.

def shown(client, key):
    return client.get('/ws/display-options').get_json()[key]


def sections(client):
    """The sections somebody made, in order, without their positions.

    Left out on purpose: unstated order is the order they arrived in, which is
    the rule the arranger leans on when it sends a list it has just dragged
    into shape.
    """
    return [{'id': s['id'], 'name': s['name']}
            for s in client.get('/ws/styles').get_json()]


def test_a_dynamic_section_takes_a_place_in_the_running_order(menu):
    saved = menu.post('/ws/styles/save', json=[
        {'dynamic': 'popular', 'name': 'Popular'},
        {'id': 0, 'name': 'Featured'},
        {'dynamic': 'unfiled', 'name': 'Other'},
    ] + sections(menu))
    assert saved.status_code == 200

    assert shown(menu, 'popular_rank') == 0
    assert shown(menu, 'unfiled_rank') == 2
    ordered = {s['name']: s['sort_order'] for s in menu.get('/ws/styles').get_json()}
    assert ordered == {'Featured': 1, 'Classics': 3, 'Tiki': 4}


def test_a_section_somebody_made_can_sit_above_popular(menu):
    """The arrangement the whole thing exists for."""
    menu.post('/ws/styles/save', json=[
        {'id': 0, 'name': 'Featured'},
        {'dynamic': 'popular', 'name': 'Popular'},
        {'dynamic': 'unfiled', 'name': 'Other'},
    ])
    featured = next(s for s in menu.get('/ws/styles').get_json()
                    if s['name'] == 'Featured')
    assert featured['sort_order'] < shown(menu, 'popular_rank')


def test_renaming_a_dynamic_section_writes_a_setting_and_not_a_row(menu):
    """And the screen that draws the menu has to see it.

    /ws/display-options answers from the copy of the settings the machine keeps
    in memory rather than from the table, so a handler that writes only the row
    renames a heading that goes on saying the old thing until somebody restarts
    the machine.
    """
    before = len(menu.get('/ws/styles').get_json())
    res = menu.post('/ws/styles/save', json=[
        {'dynamic': 'popular', 'name': 'Crowd favourites'},
    ])
    assert res.status_code == 200
    assert res.get_json() == [], "a dynamic section is not a row to hand back"
    assert len(menu.get('/ws/styles').get_json()) == before
    assert shown(menu, 'popular_label') == 'Crowd favourites'


def test_a_list_without_them_leaves_them_where_they_are(menu):
    """Every caller that has never heard of them still behaves as it did."""
    menu.post('/ws/styles/save', json=[{'dynamic': 'popular', 'name': 'Popular',
                                        'sort_order': 4}])
    menu.post('/ws/styles/save', json=sections(menu))
    assert shown(menu, 'popular_rank') == 4


def test_a_dynamic_section_needs_a_name_like_any_other(menu):
    res = menu.post('/ws/styles/save', json=[{'dynamic': 'unfiled', 'name': ' '}])
    assert res.status_code == 400


def test_a_section_cannot_take_the_name_of_a_heading_on_the_same_menu(menu):
    """Two headings called Other is the muddle this replaced. A bar that wants
    a curated Other renames the automatic one first."""
    res = menu.post('/ws/styles/save', json=[
        {'dynamic': 'unfiled', 'name': 'Other'},
        {'id': 0, 'name': 'other'},
    ])
    assert res.status_code == 400
    assert 'cannot both be called' in res.get_data(as_text=True)


def test_a_dynamic_section_cannot_claim_a_row(menu):
    classics = next(s for s in menu.get('/ws/styles').get_json()
                    if s['name'] == 'Classics')
    res = menu.post('/ws/styles/save', json=[
        {'id': classics['id'], 'dynamic': 'popular', 'name': 'Popular'},
    ])
    assert res.status_code == 400
    assert menu.get('/ws/styles').get_json(), "Classics is still a section"


def test_the_menu_has_one_of_each_dynamic_section(menu):
    res = menu.post('/ws/styles/save', json=[
        {'dynamic': 'popular', 'name': 'Popular'},
        {'dynamic': 'popular', 'name': 'Also popular'},
    ])
    assert res.status_code == 400


def test_a_dynamic_kind_the_menu_does_not_have_is_refused(menu):
    res = menu.post('/ws/styles/save', json=[{'dynamic': 'featured',
                                              'name': 'Featured'}])
    assert res.status_code == 422


def test_hiding_a_section_is_not_the_section_list_s_business(menu):
    """The switch is one setting with nothing to renumber, so it goes the way
    every other setting does."""
    assert shown(menu, 'show_unfiled') is True
    assert menu.post('/ws/options', json={'options': {'show_unfiled': False},
                                          'logout': False}).status_code == 200
    assert shown(menu, 'show_unfiled') is False
    assert names(menu) == ['Martini', 'Negroni', 'Mai Tai', 'Something New'], \
        "what the menu draws is the screen's business, not the endpoint's"
