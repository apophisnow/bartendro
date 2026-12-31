# -*- coding: utf-8 -*-
"""Which drinks the machine says it can make, and what it reaches for.

Both questions are answered by the ingredient tree, and both have to give the
same answer: a menu offering a drink the pour then refuses is worse than one
that never offered it.
"""
import pytest

from conftest import FakeDriver

from bartendro import db, substitution
from bartendro.mixer import LEVEL_OK, LEVEL_OUT, Mixer
from bartendro.model.dispenser import Dispenser
from bartendro.model.drink import Drink
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.drink_name import DrinkName
from bartendro.model.ingredient import Ingredient


class FakeCache(dict):
    def get(self, key):
        return None

    def set(self, key, value):
        self[key] = value

    def delete(self, key):
        self.pop(key, None)


@pytest.fixture
def bar(tree, options, globals_stub):
    """Stock the machine, write a menu, and ask what can be made."""
    state = {}

    def stock(loadout, missing=()):
        """`missing` names zero-based positions whose pump is unplugged."""
        for number, (ingredient_id, level) in enumerate(loadout, start=1):
            dispenser = Dispenser(db.session.get(Ingredient, ingredient_id))
            dispenser.id = number
            dispenser.level_state = level
            db.session.add(dispenser)
        db.session.commit()
        state['count'] = len(loadout)
        state['missing'] = missing

    def menu(recipes):
        """{drink name: [line]} -> {name: drink id}.

        A line is an ingredient id, or a pair of one and the fields to set on
        it -- `manual`, a unit -- for the recipes whose point is that the
        pumps are not pouring all of it.
        """
        ids = {}
        for name, ingredient_ids in recipes.items():
            drink = Drink()
            drink.name = DrinkName(name, name)
            drink.desc = ''
            drink.available = True
            drink.popular = False
            db.session.add(drink)
            db.session.flush()
            for spec in ingredient_ids:
                ingredient_id, fields = spec if isinstance(spec, tuple) else (spec, {})
                line = DrinkIngredient(
                    drink=drink, ingredient=db.session.get(Ingredient, ingredient_id), value=1)
                for field, value in fields.items():
                    setattr(line, field, value)
                db.session.add(line)
            ids[name] = drink.id
        db.session.commit()
        state['ids'] = ids
        return ids

    def available():
        bot = Mixer.__new__(Mixer)
        bot.mc = FakeCache()
        bot.disp_count = state['count']
        bot.driver = FakeDriver(state['count'], state.get('missing', ()))
        makeable = set(bot.get_available_drink_list())
        return {name for name, drink_id in state['ids'].items() if drink_id in makeable}

    return type('Bar', (), {'stock': staticmethod(stock), 'menu': staticmethod(menu),
                            'available': staticmethod(available)})


# --- what the tree makes available -----------------------------------------

def test_a_loaded_bottle_answers_for_its_category(bar):
    bar.stock([(13, LEVEL_OK)])                       # Absolut Citron only
    bar.menu({'cosmo': [12]})                         # recipe asks for Citrus Vodka
    assert bar.available() == {'cosmo'}


def test_it_answers_two_levels_up(bar):
    bar.stock([(3, LEVEL_OK)])                        # Eagle Rare only
    bar.menu({'old fashioned': [1]})                  # recipe asks for Whiskey
    assert bar.available() == {'old fashioned'}


def test_a_cut_edge_stops_it_answering_higher(bar):
    bar.stock([(13, LEVEL_OK)])                       # Absolut Citron only
    bar.menu({'cosmo': [12], 'vodka soda': [10]})     # Citrus Vodka, then plain Vodka
    assert bar.available() == {'cosmo'}, "citrus vodka is not plain vodka"


def test_an_empty_bottle_makes_nothing(bar):
    bar.stock([(13, LEVEL_OUT)])
    bar.menu({'cosmo': [12]})
    assert bar.available() == set()


def test_a_spare_bottle_keeps_the_drink_on(bar):
    bar.stock([(13, LEVEL_OUT), (13, LEVEL_OK)])
    bar.menu({'cosmo': [12]})
    assert bar.available() == {'cosmo'}


def test_a_recipe_naming_a_product_is_not_satisfied_by_its_category(bar):
    bar.stock([(12, LEVEL_OK)])                       # the generic bottle
    bar.menu({'citron martini': [13]})                # recipe insists on Absolut Citron
    assert bar.available() == set()


# --- lines the pumps were never going to pour -------------------------------
#
# The menu resolves these to "a person's job" and offers the drink. This list
# used to demand every line be plumbed in, so it left the drink out -- and
# `_state_pre_pour` refuses every pour while the list is empty. A bar with the
# spirits on the pumps and a lemon on the counter could pour nothing at all.

def test_a_by_hand_ingredient_does_not_block_the_drink(bar):
    """The lemon squeezed in by hand is not a thing the pumps can be out of."""
    bar.stock([(3, LEVEL_OK)])                        # Eagle Rare, and nothing else
    bar.menu({'sour': [1, (10, {'manual': 1})]})      # Whiskey, plus vodka by hand
    assert bar.available() == {'sour'}


def test_a_dash_does_not_block_the_drink(bar):
    """Below what a pump can meter, so always somebody's own pour."""
    from bartendro.model import units

    bar.stock([(3, LEVEL_OK)])
    bar.menu({'old fashioned': [1, (10, {'unit': units.UNIT_DASH})]})
    assert bar.available() == {'old fashioned'}


def test_a_missing_pumped_ingredient_still_blocks(bar):
    """The other half of the rule: skipping too much would put a drink on the
    menu that the pour then refuses, which is what this list is here to stop."""
    bar.stock([(3, LEVEL_OK)])
    bar.menu({'vodka sour': [1, 10]})                 # vodka is on no pump
    assert bar.available() == set()


def test_a_recipe_the_pumps_do_not_touch_is_not_a_drink_they_can_make(bar):
    """Every line by hand is a page of instructions. Counting it would say the
    machine can still make something when not one pump is loaded."""
    bar.stock([(3, LEVEL_OK)])
    bar.menu({'shaken by hand': [(10, {'manual': 1}), (12, {'manual': 1})]})
    assert bar.available() == set()


# --- the generic bottle and the specific one, side by side -----------------

@pytest.fixture
def pair(bar):
    """Dispenser 1 holds Absolut Citron, dispenser 2 the generic Citrus Vodka."""
    return bar


def test_the_exact_bottle_is_preferred_when_both_are_full(pair):
    pair.stock([(13, LEVEL_OK), (12, LEVEL_OK)])
    loaded = _dispensers()
    assert substitution.resolve(_ingredient(12), loaded).id == 12


def test_an_empty_generic_falls_through_to_the_specific_one(pair):
    pair.stock([(13, LEVEL_OK), (12, LEVEL_OUT)])
    assert substitution.resolve(_ingredient(12), _dispensers()).id == 13


def test_an_empty_specific_does_not_climb_to_the_generic(pair):
    pair.stock([(13, LEVEL_OUT), (12, LEVEL_OK)])
    assert substitution.resolve(_ingredient(13), _dispensers()) is None


def test_both_empty_resolves_to_nothing(pair):
    pair.stock([(13, LEVEL_OUT), (12, LEVEL_OUT)])
    assert substitution.resolve(_ingredient(12), _dispensers()) is None


# --- what a loaded bottle stands in for ------------------------------------

def test_satisfied_by_walks_up_until_an_edge_is_cut(tree):
    assert substitution.satisfied_by(_ingredient(3)) == [3, 2, 1]
    assert substitution.satisfied_by(_ingredient(13)) == [13, 12]
    assert substitution.satisfied_by(_ingredient(11)) == [11, 10]


def _ingredient(id):
    return db.session.get(Ingredient, id)


def _dispensers():
    from bartendro.view.ws.drink import _dispenser_map
    return _dispenser_map()


# --- what the pour endpoint says when it cannot ----------------------------

def test_an_empty_bottle_is_reported_as_empty_not_missing(bar, client):
    bar.stock([(13, LEVEL_OUT)])
    res = client.post('/ws/drink/0/pour', json={'volumes': {'13': 44}})
    assert res.status_code == 400
    assert 'empty' in res.get_data(as_text=True)


def test_an_ingredient_with_no_dispenser_is_reported_as_missing(bar, client):
    bar.stock([(11, LEVEL_OK)])
    res = client.post('/ws/drink/0/pour', json={'volumes': {'13': 44}})
    assert res.status_code == 400
    body = res.get_data(as_text=True)
    assert 'not loaded' in body and 'empty' not in body


def test_the_generic_bottle_drains_then_the_specific_one_takes_over(bar):
    """The case of one dispenser set to a category and another to a product.

    Both hold citrus vodka. The recipe asks for the category, so the bottle
    labelled with the category pours until it is dry; only then does the drink
    fall through to the specific bottle. One runs out completely and can be
    swapped, and the drink stays on the menu throughout.
    """
    bar.stock([(12, LEVEL_OK), (13, LEVEL_OK)])
    bar.menu({'cosmo': [12]})

    generic, specific = _dispenser(1), _dispenser(2)

    assert bar.available() == {'cosmo'}
    assert substitution.resolve(_ingredient(12), _dispensers()).id == 12

    generic.level_state = LEVEL_OUT
    db.session.commit()

    assert bar.available() == {'cosmo'}, "the spare keeps it on the menu"
    assert substitution.resolve(_ingredient(12), _dispensers()).id == 13

    specific.level_state = LEVEL_OUT
    db.session.commit()

    assert bar.available() == set()
    assert substitution.resolve(_ingredient(12), _dispensers()) is None


def _dispenser(id):
    return db.session.get(Dispenser, id)


def test_an_external_ingredient_is_always_a_person_s_job(bar, client):
    """The mixer skips them outright, so the editor must not call them missing.

    Nothing is ever plumbed for an egg white or a sprig of mint, and a recipe
    saying so is complete rather than short of something.
    """
    mint = db.session.get(Ingredient, 11)
    mint.name = 'Mint'
    mint.external = True
    db.session.commit()

    bar.stock([(3, LEVEL_OK)])
    ids = bar.menu({'julep': [3, 11]})

    rows = client.get('/ws/drinks').get_json()
    julep = next(d for d in rows if d['id'] == ids['julep'])
    line = next(i for i in julep['ingredients'] if i['ingredient_id'] == 11)

    assert line['role'] == 'hand'
    assert line['manual'] is True
    assert bar.available() == {'julep'}, "and the drink stays makeable"


def test_a_bottle_on_an_unplugged_pump_is_not_on_the_menu(bar):
    """The menu has to agree with the pour, gap and all."""
    bar.stock([(3, LEVEL_OK), (13, LEVEL_OK)], missing=[1])
    bar.menu({'old fashioned': [1], 'cosmo': [12]})
    assert bar.available() == {'old fashioned'}


def test_advisor_respects_substitution_edges_and_counts_interest_once(client, bar):
    bar.stock([(13, LEVEL_OK)])
    ids = bar.menu({'citrus': [12], 'plain': [10]})
    for _ in range(2):
        assert client.post('/ws/advisor/interest/%s' % ids['plain']).status_code == 200
    assert client.post('/ws/advisor/interest/%s' % ids['citrus']).status_code == 400
    snapshot = client.get('/ws/advisor').get_json()
    vodka = next(b for b in snapshot['bottles'] if b['id'] == 10)
    assert [11] in vodka['alternatives']
    assert [13] not in vodka['alternatives']
    assert 12 in vodka['review']
    assert {r['name']: r['requests'] for r in snapshot['recipes']} == {'plain': 1, 'citrus': 0}


def test_manual_pantry_outage_and_reset(client, bar):
    bar.stock([(3, LEVEL_OK)])
    ids = bar.menu({'test': [1, (10, {'manual': True})]})
    snapshot = client.get('/ws/advisor').get_json()
    name, = snapshot['recipes'][0]['manual']
    for value in (False, True, None):
        assert client.post('/ws/advisor/pantry', json={'name': name, 'stocked': value}).status_code == 200
        assert client.get('/ws/advisor').get_json()['pantry'].get(name) is value
        from bartendro.view.ws.drink import _drink_json, _dispenser_map
        result = _drink_json(db.session.get(Drink, ids['test']), _dispenser_map(), {})
        assert result['available'] == (value is not False)


def _policy_recipe(client, mode, preferred=0, alternatives=(), ingredient=1):
    return client.post('/ws/recipe/save', json={
        'name': 'Choice', 'available': True,
        'ingredients': [{'ingredient_id': ingredient, 'unit': 'ml', 'value': 30,
                         'choice': {'mode': mode, 'preferred': preferred,
                                    'alternatives': list(alternatives)}}]})


def test_preference_uses_actual_product_and_falls_back(bar, client):
    bar.stock([(1, LEVEL_OK), (3, LEVEL_OK)])
    _ingredient(3).abv = 45
    _ingredient(1).abv = 30
    db.session.commit()
    result = _policy_recipe(client, 'prefer', 3)
    assert result.status_code == 200, result.text
    line = result.json['ingredients'][0]
    assert line['preferred_name'] == 'Eagle Rare'
    assert line['poured_as']['ingredient_id'] == 3
    assert line['abv'] == 45
    db.session.get(Dispenser, 2).level_state = LEVEL_OUT
    db.session.commit()
    line = client.get('/ws/drinks').json[0]['ingredients'][0]
    assert line['choice']['preferred'] == 3
    assert line['expected_abv'] == 45 and line['abv'] == 30
    assert line['poured_as'] is None and line['dispensed']
    assert client.get('/ws/advisor').json['recipes'][0]['choices']['1']['preferred'] == 3


def test_exact_blocks_descendants_in_menu_mixer_and_pour(bar, client):
    bar.stock([(3, LEVEL_OK)])
    result = _policy_recipe(client, 'exact').json
    assert not result['available']
    assert client.post('/ws/drink/%d/pour' % result['id'], json={'volumes': {'1': 30}}).status_code == 400
    bar.menu({'other': [1]})
    assert bar.available() == {'other'}


def test_approved_alternative_is_recipe_scoped(bar, client):
    bar.stock([(12, LEVEL_OK)])
    assert _policy_recipe(client, 'prefer', 12, ingredient=10).status_code == 400
    db.session.rollback()
    result = _policy_recipe(client, 'any', alternatives=[12], ingredient=10)
    assert result.status_code == 200, result.text
    assert result.json['ingredients'][0]['poured_as']['ingredient_id'] == 12
    assert substitution.resolve(_ingredient(10), _dispensers()) is None


def test_merge_retires_only_unattached_leaf_and_preserves_history(bar, client):
    from bartendro.model.pour import Pour, PourIngredient
    bar.stock([(3, LEVEL_OK)])
    bar.menu({'bourbon': [4]})
    pour = Pour()
    db.session.add(pour)
    db.session.flush()
    db.session.add(PourIngredient(pour_id=pour.id, ingredient_id=4, ml=10))
    db.session.commit()
    assert client.post('/ws/ingredients/merge', json={'source': 3, 'target': 4}).status_code == 400
    res = client.post('/ws/ingredients/merge', json={'source': 4, 'target': 3})
    assert res.status_code == 200, res.text
    assert client.get('/ws/drinks').json[0]['ingredients'][0]['ingredient_id'] == 3
    assert 4 not in [i['id'] for i in client.get('/ws/ingredients').json]
    assert db.session.query(PourIngredient).one().ingredient_id == 4
