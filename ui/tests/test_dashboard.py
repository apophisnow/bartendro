# -*- coding: utf-8 -*-
"""The board on the wall, and the one behind the bar.

Two dashboards over one history, and the whole of the difference between them
is who is standing in front of the screen. The public one hangs where the
party can see it; the admin one is read by whoever is running the bar.

So most of what is worth testing here is the boundary. A guest may see what is
being poured and how the night is going, and -- in the live feed, and only
there -- who each of the last few drinks was for, which is what a bartender
says out loud to the same room. A guest may not see how much of which bottle
has gone, what any of it cost, or how much anybody has had. The way that is
kept true is that the public board is its own endpoint with its own list of
fields, rather than the report with some keys deleted.
"""
import json
import time

import pytest

from bartendro import app, db
from bartendro.model.ingredient import Ingredient
from bartendro.model.pour import Pour, PourIngredient
from bartendro.model.user import User, ROLE_ADMIN, ROLE_GUEST, ROLE_STAFF

NOW = int(time.time())
HOUR = 3600


@pytest.fixture
def party(client, options):
    """An evening: three people, a priced gin, and a few hours of pouring."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    gin = Ingredient(name='Gin', desc='', abv=40)
    gin.id = 1
    gin.bottle_ml = 750
    gin.bottle_cost = 24
    db.session.add(gin)

    for name, role in (('karl', ROLE_ADMIN), ('jo', ROLE_STAFF),
                       ('sam', ROLE_GUEST), ('robin', ROLE_GUEST)):
        user = User(name, role, NOW)
        user.set_password('boozemeup')
        db.session.add(user)
    db.session.commit()
    people = {u.name: u.id for u in db.session.query(User).all()}

    def pour(when, name, ml, who):
        row = Pour(time=when, drink_name=name, size_ml=ml, user_id=who)
        db.session.add(row)
        db.session.flush()
        db.session.add(PourIngredient(pour_id=row.id, ingredient_id=1, ml=ml,
                                      abv=40, cost=ml * 24 / 750))
        return row

    pour(NOW - 3 * HOUR, 'Negroni', 90, people['sam'])
    pour(NOW - 2 * HOUR, 'Negroni', 90, people['sam'])
    pour(NOW - 2 * HOUR, 'Martini', 120, people['robin'])
    pour(NOW - HOUR, 'Negroni', 90, people['sam'])
    # A shot, and one nobody swiped for.
    pour(NOW - HOUR, '', 44, people['robin'])
    pour(NOW - HOUR, 'Martini', 120, None)
    db.session.commit()

    yield client, people
    app.config['LOGIN_DISABLED'] = was_disabled


def board(client, query=''):
    res = client.get('/ws/dashboard%s' % query)
    assert res.status_code == 200
    return res.get_json()


def login(client, name):
    return client.post('/ws/session',
                       json={'name': name, 'password': 'boozemeup'})


# --- what the room may see --------------------------------------------------

def test_the_public_board_needs_no_login(party):
    client, _ = party
    assert client.get('/ws/dashboard').status_code == 200


def test_it_counts_everything_the_pumps_ran_for(party):
    client, _ = party
    body = board(client)
    assert body['poured']['count'] == 6
    assert body['poured']['volume_ml'] == 554


def test_it_still_tells_a_drink_from_a_shot(party):
    """Fifteen test shots while stocking are not fifteen drinks."""
    client, _ = party
    body = board(client)
    assert body['drinks']['count'] == 5
    assert body['shots']['count'] == 1
    assert body['drinks']['count'] + body['shots']['count'] == body['poured']['count']


def test_the_leaderboard_is_drinks_not_people(party):
    client, _ = party
    body = board(client)
    assert [d['name'] for d in body['top_drinks']] == ['Negroni', 'Martini']
    assert body['top_drinks'][0]['count'] == 3


def test_people_are_a_number_and_never_a_list(party):
    client, _ = party
    body = board(client)
    assert body['people'] == 2


def test_it_charts_the_evening_by_the_hour(party):
    client, _ = party
    body = board(client, '?hours=12')
    assert body['bucket'] == 'hour'
    assert sum(b['count'] for b in body['series']) == 6


# --- what it must not say ---------------------------------------------------

def test_names_reach_the_wall_only_through_the_feed(party):
    """The feed is the one place a name belongs, and the rest of the board is
    still counts. Checked against the serialised body with the feed taken out,
    so a field added later cannot smuggle one through the way this test was
    written to catch."""
    import json

    client, people = party
    body = board(client)
    body.pop('recent')
    rest = json.dumps(body).lower()
    for name in people:
        assert name.lower() not in rest


def test_the_feed_says_who_ordered_what(party):
    """What a bartender says out loud, on a screen, to the same room."""
    client, _ = party
    feed = board(client)['recent']

    assert [(r['name'], r['drink']) for r in feed[:3]] == [
        ('', 'Martini'), ('robin', 'shot of Gin'), ('sam', 'Negroni')], "newest first"


def test_a_shot_is_an_order_and_reaches_the_feed(party):
    """It used to be dropped. The filter was `drink_name != ''`, on the
    grounds that a nameless pour was somebody stocking the machine -- but a
    test dispense has never been written to this table at all, so the only
    thing that filter removed was guests ordering shots.

    Named for the bottle, because with no recipe behind it that is the only
    thing there is to call it.
    """
    client, _ = party
    feed = board(client)['recent']

    assert len(feed) == 6, "five drinks and the shot"
    assert 'shot of Gin' in [r['drink'] for r in feed]
    assert all(r['drink'] for r in feed), "everything on the wall is named"


def test_the_feed_carries_a_face_to_go_with_the_name(party):
    """A room recognises a photograph well before it reads a word, which is the
    whole reason to put one on a wall. It goes out on the same terms the name
    does -- the guest took it, on the tablet, to be recognised by."""
    client, people = party
    db.session.get(User, people['sam']).photo = '/static/images/people/sam.jpg'
    db.session.commit()

    feed = board(client)['recent']
    sams = [r for r in feed if r['name'] == 'sam']
    assert sams and all(r['photo'] == '/static/images/people/sam.jpg' for r in sams)


def test_a_face_is_not_a_second_way_to_leak_a_name(party):
    """Most people have none -- staff are made on the people page and never sit
    in front of the camera -- and a pour nobody swiped for has nobody to have
    one. Empty rather than absent, so the screen has one thing to check."""
    client, _ = party
    feed = board(client)['recent']

    assert all('photo' in r for r in feed)
    assert all(r['photo'] == '' for r in feed), "nobody in the fixture has one"
    # The pour nobody claimed carries neither.
    assert (feed[0]['name'], feed[0]['photo']) == ('', '')


def test_a_pour_nobody_swiped_for_carries_no_name(party):
    """Which is what actually happened. The screen says "somebody"."""
    client, _ = party
    assert board(client)['recent'][0]['name'] == ''


def test_the_feed_is_capped(party):
    """A feed nobody can read from the sofa is not doing its job."""
    from bartendro.view.ws.report import FEED_LENGTH

    client, people = party
    for n in range(FEED_LENGTH + 5):
        db.session.add(Pour(time=NOW, drink_name='Highball %d' % n,
                            size_ml=90, user_id=people['sam']))
    db.session.commit()

    assert len(board(client)['recent']) == FEED_LENGTH


def test_the_feed_says_nothing_about_how_much_anybody_has_had(party):
    """The newest few pours, not a tally per person -- so the wall cannot be
    read as a running count of who is drunk. That number needs a login.

    The whole set rather than the absence of particular keys, so a field added
    later has to be argued for here before it can reach a public screen. `photo`
    was argued for and added: it says the same thing the name already says, to
    the same room, about somebody who took the picture to be recognised by. A
    tally would not pass this line, and that is the point of it.
    """
    client, _ = party
    for row in board(client)['recent']:
        assert set(row) == {'name', 'photo', 'drink', 'at'}


def test_no_money_reaches_the_wall(party):
    client, _ = party
    body = board(client)
    assert 'cost' not in body
    assert not any('cost' in key for key in body)


def test_no_ingredient_breakdown_reaches_the_wall(party):
    """Per-ingredient volumes say how the bar is stocked, which is the
    operator's business and not the room's.

    Checked against the body with the feed taken out, the same way names are.
    A bottle can be named inside the feed -- "Robin ordered a shot of Gin" is
    one order, said the way a bartender would say it, and /ws/shots already
    lists every bottle on the machine to anybody who asks. What must not appear
    is the tally underneath: how much Gin has gone, which is a fact about the
    stock rather than about a drink.
    """
    import json

    client, _ = party
    body = board(client)
    body.pop('recent')
    rest = json.dumps(body)
    assert 'Gin' not in rest
    assert 'ingredient' not in rest.lower()


def test_the_feed_names_a_bottle_but_never_a_volume(party):
    """The line between the two, on the side that does reach the room."""
    client, _ = party
    for row in board(client)['recent']:
        assert set(row) == {'name', 'photo', 'drink', 'at'}, "no ml, no count"


def test_the_public_fields_are_a_fixed_list(party):
    """A field added to the report later must not appear on a wall because
    nobody remembered to exclude it. This fails when one does."""
    client, _ = party
    assert set(board(client)) == {
        'begin', 'end', 'poured', 'drinks', 'shots', 'people',
        'top_drinks', 'recent', 'series', 'bucket', 'bucket_span'}


# --- and what the bar sees ---------------------------------------------------

def test_the_report_still_needs_a_login(party):
    client, _ = party
    assert client.get('/ws/reports/pours').status_code in (401, 403)


def test_the_report_ranks_the_drinkers(party):
    client, _ = party
    login(client, 'karl')
    body = client.get('/ws/reports/pours?hours=12').get_json()
    assert [u['name'] for u in body['top_users']] == ['sam', 'robin']
    assert body['top_users'][0]['count'] == 3
    assert body['top_users'][0]['volume_ml'] == 270


def test_a_drinker_carries_what_they_cost(party):
    client, _ = party
    login(client, 'karl')
    body = client.get('/ws/reports/pours?hours=12').get_json()
    sam = body['top_users'][0]
    assert sam['cost_known'] is True
    assert sam['cost'] == pytest.approx(270 * 24 / 750, abs=0.01)


def test_an_unpriced_bottle_leaves_a_drinker_unpriced(party):
    """Same rule as everywhere else: unpriced is not free."""
    client, people = party
    row = Pour(time=NOW - HOUR, drink_name='Mystery', size_ml=50,
               user_id=people['sam'])
    db.session.add(row)
    db.session.flush()
    tonic = Ingredient(name='Tonic', desc='')
    tonic.id = 2
    db.session.add(tonic)
    db.session.add(PourIngredient(pour_id=row.id, ingredient_id=2, ml=50))
    db.session.commit()

    login(client, 'karl')
    body = client.get('/ws/reports/pours?hours=12').get_json()
    sam = [u for u in body['top_users'] if u['name'] == 'sam'][0]
    assert sam['cost_known'] is False


def test_a_pour_nobody_swiped_for_belongs_to_nobody(party):
    """Not a gap: an unattributed pour is an ordinary thing, and it must not
    be quietly filed under whoever poured last."""
    client, _ = party
    login(client, 'karl')
    body = client.get('/ws/reports/pours?hours=12').get_json()
    assert sum(u['count'] for u in body['top_users']) == 5
    assert body['people'] == 2


# --- staying off the wall ----------------------------------------------------

def test_a_guest_can_keep_their_name_off_the_wall(party):
    """Theirs to decide. The board says who ordered what, which is a bartender
    saying it out loud -- and a thing somebody can reasonably not want."""
    client, people = party
    sam = db.session.get(User, people['sam'])
    sam.photo = '/static/images/people/sam.jpg'
    sam.hide_on_wall = True
    db.session.commit()

    feed = board(client)['recent']

    assert 'sam' not in [r['name'] for r in feed]
    assert all(r['photo'] == '' for r in feed), "the face goes with the name"
    # The drinks are still there. The room can see the machine working; it just
    # does not learn whose round it was.
    assert [r['drink'] for r in feed].count('Negroni') == 3


def test_hiding_a_name_does_not_hide_anybody_else(party):
    client, people = party
    db.session.get(User, people['sam']).hide_on_wall = True
    db.session.commit()

    assert 'robin' in [r['name'] for r in board(client)['recent']]


def test_it_is_off_until_somebody_asks_for_it(party):
    """A feed of anonymous drinks is not a feed, so the default is the board
    the machine has always shown."""
    client, _ = party
    assert 'sam' in [r['name'] for r in board(client)['recent']]


def test_the_staff_report_still_says_who_poured_what(party):
    """Only the wall. The reports behind a login are the machine's record of
    its own night, and opting out of a display is not opting out of service."""
    client, people = party
    db.session.get(User, people['sam']).hide_on_wall = True
    db.session.commit()
    login(client, 'karl')

    res = client.get('/ws/reports/pours?hours=12')
    assert res.status_code == 200
    assert 'sam' in json.dumps(res.get_json()), "staff still see it"


def test_the_bar_can_turn_names_off_for_the_whole_room(party, options):
    """One answer for everybody, for a room where announcing the round is not
    wanted at all -- a venue, a shared space, a party people did not choose to
    be at."""
    client, _ = party
    db.session.get(User, _['sam']).photo = '/static/images/people/sam.jpg'
    db.session.commit()
    options.wall_shows_names = False

    feed = board(client)['recent']

    assert all(r['name'] == '' for r in feed)
    assert all(r['photo'] == '' for r in feed)
    # The drinks are still there. The room can see the machine working.
    assert len(feed) == 6
    assert 'shot of Gin' in [r['drink'] for r in feed]


def test_names_are_on_until_the_bar_says_otherwise(party, options):
    """A feed of anonymous drinks is barely a feed, and announcing the round is
    most of what the board is for."""
    client, _ = party
    assert options.wall_shows_names is True
    assert 'sam' in [r['name'] for r in board(client)['recent']]


def test_either_switch_being_no_is_no(party, options):
    """The bar's answer and the guest's own are not a precedence question."""
    client, people = party
    db.session.get(User, people['sam']).hide_on_wall = True
    db.session.commit()

    options.wall_shows_names = True
    assert 'sam' not in [r['name'] for r in board(client)['recent']], "their own no stands"

    options.wall_shows_names = False
    assert 'robin' not in [r['name'] for r in board(client)['recent']], "and so does the bar's"


def test_turning_names_off_does_not_touch_the_staff_report(party, options):
    """Only the wall. The reports behind a login are the machine's record of
    its own night."""
    client, _ = party
    options.wall_shows_names = False
    login(client, 'karl')

    body = client.get('/ws/reports/pours?hours=12').get_json()
    assert 'sam' in json.dumps(body)
