# -*- coding: utf-8 -*-
"""The blood-alcohol estimate, over the wire.

The arithmetic is tested in test_bac.py against no database at all. What is
tested here is everything around it: who may ask for whose, that the strength
recorded on the pour is preferred over the one the catalogue happens to hold
now, and that somebody who never said what they weigh still gets an answer
with the assumption attached rather than a refusal.
"""
import time

import pytest

from bartendro import app, bac, db
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient
from bartendro.model.pour import Pour, PourIngredient
from bartendro.model.user import User, ROLE_ADMIN, ROLE_GUEST, ROLE_STAFF

NOW = int(time.time())
HOUR = 3600


@pytest.fixture
def party(client):
    """Three drinkers, a bottle of gin, and an evening behind them."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    gin = Ingredient(name='Gin', desc='', abv=40)
    gin.id = 1
    db.session.add(gin)
    tonic = Ingredient(name='Tonic', desc='', abv=0)
    tonic.id = 2
    db.session.add(tonic)

    for name, role, weight, sex in (('karl', ROLE_ADMIN, 180, 'male'),
                                    ('jo', ROLE_STAFF, 0, ''),
                                    ('sam', ROLE_GUEST, 140, 'female'),
                                    ('robin', ROLE_GUEST, 0, '')):
        user = User(name, role, NOW)
        user.set_password('boozemeup' if role != ROLE_GUEST else 'x')
        user.weight_lb = weight
        user.sex = sex
        db.session.add(user)
    db.session.commit()

    people = {u.name: u.id for u in db.session.query(User).all()}

    def pour(when, who, ml, ingredient=1, abv=None):
        row = Pour(time=when, drink_name='Gin', size_ml=int(ml), user_id=who)
        db.session.add(row)
        db.session.flush()
        db.session.add(PourIngredient(pour_id=row.id, ingredient_id=ingredient,
                                      ml=ml, abv=abv))
        return row

    # Sam has had three doubles in the last two hours; robin one gin; karl
    # nothing but tonic, which is the interesting zero.
    pour(NOW - 2 * HOUR, people['sam'], 60)
    pour(NOW - HOUR, people['sam'], 60)
    pour(NOW - 600, people['sam'], 60)
    pour(NOW - 1800, people['robin'], 44)
    pour(NOW - 1800, people['karl'], 200, ingredient=2)
    db.session.commit()

    yield client, people
    app.config['LOGIN_DISABLED'] = was_disabled


def login(client, name, password):
    return client.post('/ws/session', json={'name': name, 'password': password})


# --- who may ask ------------------------------------------------------------

def test_nobody_logged_in_gets_no_estimate(party):
    client, _ = party
    assert client.get('/ws/bac/me').status_code == 401


def test_a_guest_may_see_their_own(party):
    client, _ = party
    login(client, 'sam', 'x')
    body = client.get('/ws/bac/me').get_json()
    assert body['bac'] > 0
    assert body['pours'] == 3


def test_a_guest_may_not_see_the_whole_bar(party):
    client, _ = party
    login(client, 'sam', 'x')
    assert client.get('/ws/bac').status_code in (401, 403)


def test_staff_may_not_either(party):
    """It is a guess about somebody's body, so it sits with the people page."""
    client, _ = party
    login(client, 'jo', 'boozemeup')
    assert client.get('/ws/bac').status_code in (401, 403)


def test_an_admin_sees_everyone_who_has_been_poured_for(party):
    client, _ = party
    login(client, 'karl', 'boozemeup')
    people = client.get('/ws/bac').get_json()['people']
    assert [p['name'] for p in people] == ['sam', 'robin']


def test_the_drunkest_is_listed_first(party):
    client, _ = party
    login(client, 'karl', 'boozemeup')
    people = client.get('/ws/bac').get_json()['people']
    assert people[0]['name'] == 'sam'
    assert people[0]['bac'] > people[1]['bac']


def test_somebody_who_only_had_tonic_is_not_listed(party):
    """Not 0.00 -- absent. A list of everybody at 0.00 buries the three
    people the number is actually for."""
    client, _ = party
    login(client, 'karl', 'boozemeup')
    people = client.get('/ws/bac').get_json()['people']
    assert 'karl' not in [p['name'] for p in people]


def test_a_quiet_night_is_an_empty_list_not_an_error(client):
    app.config['LOGIN_DISABLED'] = True
    assert client.get('/ws/bac').get_json() == {'people': []}


# --- what it is worked out from ---------------------------------------------

def test_the_strength_written_on_the_pour_wins(party):
    """The whole reason abv is copied onto the line.

    Re-pointing a pump at something weaker must not retroactively sober
    everybody up. The catalogue says 40%; this line says it was 5%.
    """
    client, people = party
    row = (db.session.query(PourIngredient)
           .join(Pour, Pour.id == PourIngredient.pour_id)
           .filter(Pour.user_id == people['robin']).one())
    row.abv = 5
    db.session.commit()

    login(client, 'karl', 'boozemeup')
    robin = [p for p in client.get('/ws/bac').get_json()['people']
             if p['name'] == 'robin'][0]
    # 44 ml at 5% is a long way short of a standard drink.
    assert robin['drinks'] < 0.2


def test_an_old_pour_falls_back_to_the_catalogue(party):
    """A row written before the strength was recorded has to use something,
    and what the bottle says now is the best guess going."""
    client, people = party
    row = (db.session.query(PourIngredient)
           .join(Pour, Pour.id == PourIngredient.pour_id)
           .filter(Pour.user_id == people['robin']).one())
    assert row.abv is None

    login(client, 'karl', 'boozemeup')
    robin = [p for p in client.get('/ws/bac').get_json()['people']
             if p['name'] == 'robin'][0]
    # 44 ml of 40% gin is very nearly one standard drink.
    assert robin['drinks'] == pytest.approx(1.0, abs=0.05)


def test_a_drink_counts_once_however_many_bottles_made_it(party):
    """The body absorbs the glass, not its parts.

    Two ingredients in one pour is one drink at one moment, and feeding the
    model two separate drinks would let the burn be applied between them.
    """
    client, people = party
    row = Pour(time=NOW - 300, drink_name='G&T', size_ml=150,
               user_id=people['robin'])
    db.session.add(row)
    db.session.flush()
    db.session.add(PourIngredient(pour_id=row.id, ingredient_id=1, ml=50))
    db.session.add(PourIngredient(pour_id=row.id, ingredient_id=2, ml=100))
    db.session.commit()

    login(client, 'robin', 'x')
    assert client.get('/ws/bac/me').get_json()['pours'] == 2


def test_yesterday_does_not_count(party):
    client, people = party
    row = Pour(time=NOW - 40 * HOUR, drink_name='Gin', size_ml=200,
               user_id=people['robin'])
    db.session.add(row)
    db.session.flush()
    db.session.add(PourIngredient(pour_id=row.id, ingredient_id=1, ml=200))
    db.session.commit()

    login(client, 'robin', 'x')
    body = client.get('/ws/bac/me').get_json()
    assert body['pours'] == 1


# --- what somebody did not say ----------------------------------------------

def test_an_unstated_build_still_gets_a_number_and_admits_it(party):
    client, _ = party
    login(client, 'robin', 'x')
    body = client.get('/ws/bac/me').get_json()
    assert body['bac'] > 0
    assert body['assumed_weight'] is True
    assert body['assumed_sex'] is True
    assert body['weight_lb'] == bac.DEFAULT_WEIGHT_LB


def test_a_stated_build_is_used_and_not_flagged(party):
    client, _ = party
    login(client, 'sam', 'x')
    body = client.get('/ws/bac/me').get_json()
    assert body['assumed_weight'] is False
    assert body['assumed_sex'] is False
    assert body['weight_lb'] == 140
    assert body['sex'] == 'female'


def test_somebody_who_has_drunk_nothing_reads_zero_with_no_pours(party):
    client, _ = party
    login(client, 'karl', 'boozemeup')
    body = client.get('/ws/bac/me').get_json()
    assert body['bac'] == 0
    # Tonic is a pour and is not a drink. Counted, and contributing nothing.
    assert body['pours'] == 0


def test_saving_a_weight_changes_the_answer(party):
    """The point of asking at all."""
    client, _ = party
    login(client, 'robin', 'x')
    before = client.get('/ws/bac/me').get_json()['bac']
    client.post('/ws/users/me', json={'weight_lb': 250, 'sex': 'male'})
    after = client.get('/ws/bac/me').get_json()
    assert after['bac'] < before
    assert after['assumed_weight'] is False


# --- being cut off ----------------------------------------------------------
#
# The bar's own limit, applied to whoever is holding the glass. Enforced here
# rather than on the screen because a screen can be reloaded, and because the
# same endpoint is what a phone or a stray curl would reach for.

from bartendro.view.ws.bac import cut_off  # noqa: E402


@pytest.fixture
def cutoff(party, options):
    """A bar that stops serving at 0.05, which sam is well past.

    Built on the shared `options` fixture rather than a namespace of its own,
    so that a handler reaching for a setting nobody has declared still raises
    where it can be seen -- which is what that fixture is for.
    """
    options.bac_cutoff = 0.05
    options.must_login_to_dispense = False
    return party


def user(name):
    return db.session.query(User).filter(User.name == name).one()


def test_somebody_over_the_line_is_cut_off(cutoff):
    over = cut_off(user('sam'))
    assert over is not None
    assert over['bac'] >= 0.05


def test_somebody_who_has_drunk_nothing_is_not(cutoff):
    assert cut_off(user('jo')) is None


def test_a_bar_with_no_cutoff_never_refuses(cutoff, options):
    options.bac_cutoff = 0
    assert cut_off(user('sam')) is None


def test_staff_are_exempt(cutoff):
    """Every drink they pour for somebody else is logged to them, so their
    estimate climbs with the evening's service rather than with their own
    drinking -- and a bartender locked out mid-party is the worse failure."""
    sam = user('sam')
    sam.role = ROLE_STAFF
    db.session.commit()
    assert cut_off(sam) is None


def test_admins_are_exempt_too(cutoff):
    sam = user('sam')
    sam.role = ROLE_ADMIN
    db.session.commit()
    assert cut_off(sam) is None


def test_nobody_swiped_means_nobody_to_cut_off(cutoff):
    """An unattributed pour is an ordinary thing here, and not the place to
    start refusing people."""
    assert cut_off(None) is None


def plumb_the_gin(options):
    """Put the gin on a pump.

    The refusal is about what is in the glass, so the machine has to be able
    to fill one: the cutoff is asked once, at the point where what would pour
    is known, and a drink nobody has plumbed never gets that far. Without this
    these two would pass on "not loaded" and prove nothing about the limit.
    """
    options.use_liquid_level_sensors = False
    dispenser = Dispenser(db.session.query(Ingredient).filter_by(id=1).one())
    dispenser.id = 1
    dispenser.level_state = 1
    db.session.add(dispenser)
    db.session.commit()


def test_the_machine_refuses_to_pour_for_somebody_over_the_line(cutoff, options):
    client, _ = cutoff
    plumb_the_gin(options)
    login(client, 'sam', 'x')
    res = client.post('/ws/shots/1')
    assert res.status_code == 403
    # The estimate is in the message: a refusal nobody can see the reason for
    # is a machine that looks broken.
    import re
    assert re.search(r'0\.\d{3}', res.get_data(as_text=True))


def test_a_drink_is_refused_as_well_as_a_shot(cutoff, options):
    """Both customer-facing pour paths, because one of them being guarded is
    the same as neither."""
    client, _ = cutoff
    plumb_the_gin(options)
    login(client, 'sam', 'x')
    res = client.post('/ws/drink/1/pour', json={'volumes': {'1': 44}})
    assert res.status_code == 403


def test_it_still_pours_for_somebody_under_the_line(cutoff, options):
    client, _ = cutoff
    options.bac_cutoff = 0.5
    login(client, 'sam', 'x')
    assert client.post('/ws/shots/1').status_code != 403


def test_staff_can_still_pour_when_they_would_have_been_cut_off(cutoff):
    client, _ = cutoff
    sam = user('sam')
    sam.role = ROLE_STAFF
    db.session.commit()
    login(client, 'sam', 'x')
    assert client.post('/ws/shots/1').status_code != 403


def test_nobody_logged_in_is_poured_for_as_before(cutoff):
    """The cutoff must not become a login requirement by the back door."""
    client, _ = cutoff
    assert client.post('/ws/shots/1').status_code != 403
