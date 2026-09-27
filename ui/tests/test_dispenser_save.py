# -*- coding: utf-8 -*-
"""Putting a bottle on a pump, which is the everyday act and the plainest one.

An ingredient and nothing else is a complete answer. That is what the dropdown
beside each pump sends, and it is the whole of what a bar with no reader, no
scales and no interest in what anything cost ever sends -- the machine it
leaves behind is the machine it always was.

What is underneath has changed. A pump no longer holds an ingredient; it holds
a *vessel*, and the vessel holds the ingredient. Loading one by hand makes an
untagged vessel: one whose identity is the pump it is standing on, which is a
true description of an anonymous bottle and is why taking it off again throws
it away. None of that is visible from here, which is the point of the tests
below -- the old workflow does not acquire a new concept.

The batch save this file used to cover is gone. It took a list of rows and its
whole risk was that a partial write might disturb a row it did not mention;
loading is one pump named in the path, so there is no list to be partial about.
"""
import pytest


@pytest.fixture
def stocked(tree):
    """Three dispensers holding Eagle Rare, Tito's and nothing much."""
    from bartendro import db
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.ingredient import Ingredient

    for number, ingredient_id in ((1, 3), (2, 11), (3, 4)):
        dispenser = Dispenser(db.session.get(Ingredient, ingredient_id))
        dispenser.id = number
        db.session.add(dispenser)
    db.session.commit()
    return tree


def loaded():
    from bartendro import db
    from bartendro.model.dispenser import Dispenser

    db.session.expire_all()
    return {d.id: d.ingredient_id
            for d in db.session.query(Dispenser).order_by(Dispenser.id).all()}


def load(client, number, ingredient_id, **rest):
    return client.post('/ws/dispenser/%d/load' % number,
                       json=dict(ingredient_id=ingredient_id, **rest))


def test_loading_one_pump_leaves_the_others_alone(stocked):
    assert load(stocked, 2, 13).status_code == 200
    assert loaded() == {1: 3, 2: 13, 3: 4}


def test_the_listing_reports_the_new_bottle(stocked):
    load(stocked, 1, 11)
    rows = stocked.get('/ws/dispensers').get_json()
    assert [(r['id'], r['ingredient_name']) for r in rows] == [
        (1, "Tito's"), (2, "Tito's"), (3, 'Buffalo Trace')]


def test_the_listing_names_the_pump_on_each_position(stocked, monkeypatch):
    """The id is the board's, the position is the port's, and a gap in the
    chain is a gap rather than the next pump along."""
    from bartendro import app

    class Chain:
        software_only = False
        dispenser_ids = [42, -1, 7]

    monkeypatch.setattr(app, 'driver', Chain(), raising=False)
    rows = stocked.get('/ws/dispensers').get_json()
    assert [(r['id'], r['pump_id']) for r in rows] == [(1, 42), (2, None), (3, 7)]


def test_without_hardware_there_is_no_pump_id(stocked, monkeypatch):
    from bartendro import app

    class Simulated:
        software_only = True
        dispenser_ids = [-1, -1, -1]

    monkeypatch.setattr(app, 'driver', Simulated(), raising=False)
    rows = stocked.get('/ws/dispensers').get_json()
    assert [r['pump_id'] for r in rows] == [None, None, None]


def test_a_dispenser_that_is_not_there_says_so(stocked):
    """Where the batch save quietly skipped it. A pump named in the path is
    either there or it is a typo, and answering 200 to a typo is how somebody
    spends ten minutes wondering why pump 99 will not stock."""
    assert load(stocked, 99, 13).status_code == 404
    assert loaded() == {1: 3, 2: 11, 3: 4}


def test_two_dispensers_may_hold_the_same_bottle(stocked):
    # Allowed -- you can plumb two bottles of the same thing. The ingredient
    # appears once whichever way, because this map answers what can be made;
    # which of the two pumps runs is settled later, at pour time.
    from bartendro.view.ws.drink import _dispenser_map

    load(stocked, 1, 11)
    assert loaded() == {1: 11, 2: 11, 3: 4}
    assert sorted(_dispenser_map()) == [4, 11]


def test_emptying_a_pump_is_saying_it_holds_nothing(stocked):
    load(stocked, 1, 0)
    assert loaded()[1] == 0


# --- and none of it shows -----------------------------------------------------
#
# The bar that wants none of this: no tags, no sizes, no prices, no counting.
# A vessel exists underneath every loaded pump now, and the whole of its job is
# to be invisible until somebody tells it something.

@pytest.fixture(params=[0, 750], ids=['unpriced', 'priced'])
def legacy(request, stocked):
    """The same bar twice: with and without a bottle size on the ingredient.

    Both halves are legacy bars, and the distinction is the one that matters.
    Typing a bottle size on the ingredients page is how a shot gets priced, and
    it is a statement about a bottle in a shop -- not about the thing standing
    on pump 1, and not a request to start counting anything.

    The priced half is the case that broke. `_stand_on` lent the catalogue's
    size to the vessel, nothing was ever put in it, and `level_for` reads a
    size with no fill as *empty* rather than as unmeasured -- so one click on
    the dropdown took that pump off the menu. Every assertion below used to be
    made about ingredient 11 alone, which has no bottle in the catalogue, so
    they all passed while the bug shipped.
    """
    from bartendro import db
    from bartendro.model.ingredient import Ingredient

    if request.param:
        tito = db.session.get(Ingredient, 11)
        tito.bottle_ml = request.param
        tito.bottle_cost = 25
        db.session.commit()
    return stocked


def test_the_plain_answer_counts_nothing(legacy, options):
    """A pump loaded with an ingredient alone reports OK and pours, exactly as
    it did before vessels existed. `counting` wants a measured vessel and a
    bottle nobody has measured is not one -- which is the fallback the whole
    feature rests on, and it has to survive there being a row there now."""
    from bartendro import levels
    from bartendro.model.dispenser import Dispenser
    from bartendro import db

    options.use_liquid_level_sensors = False
    load(legacy, 1, 11)

    db.session.expire_all()
    pump = db.session.get(Dispenser, 1)
    assert levels.counting(pump) is None
    assert levels.trusted(pump) is False
    assert levels.state_of(pump) == levels.LEVEL_OK


def test_and_the_pump_still_pours(legacy, options):
    """The consequence, said in the words the menu uses. `state_of` reading OUT
    is not a cosmetic wrong answer -- `_pourable` is what the availability
    filter asks, and a pump that fails it loses its drinks."""
    from bartendro.view.ws.drink import _pourable
    from bartendro.model.dispenser import Dispenser
    from bartendro import db

    options.use_liquid_level_sensors = False
    load(legacy, 1, 11)

    db.session.expire_all()
    assert _pourable(db.session.get(Dispenser, 1)) is True


def test_the_plain_answer_describes_nothing(legacy):
    """Nothing for a screen to draw. The vessel has no tag, no shape, no size
    and no fill, so every row the dispensers page could put under the bottle
    has nothing to say and the card stays as it was.

    `capacity_ml` is the one that carries the bug: a size here is what
    `isDescribed` reads to decide the card draws a bottle block at all, so the
    priced bar got a block headed "750 ml" with no name after it."""
    load(legacy, 1, 11)

    [vessel] = legacy.get('/ws/vessels').get_json()['vessels']
    assert vessel['nfc_uid'] == ''
    assert vessel['type_id'] == 0
    assert vessel['capacity_ml'] is None
    assert vessel['filled_at'] == 0
    assert vessel['cost'] == 0


def test_saying_more_is_what_starts_the_counting(stocked, options):
    """And the upgrade path, which is the same act with more in it. Nothing
    changes until somebody says how big the bottle is and that it is full."""
    from bartendro import levels
    from bartendro.model.dispenser import Dispenser
    from bartendro import db

    options.use_liquid_level_sensors = False
    load(stocked, 1, 11, capacity_ml=750, fill=True)

    db.session.expire_all()
    pump = db.session.get(Dispenser, 1)
    assert levels.trusted(pump) is True
    assert levels.state_of(pump) == levels.LEVEL_OK


class HandStub:
    """A driver that records what it was told and claims no hardware.

    Only the three calls running a pump by hand makes. Enough to get past the
    driver and see what the endpoint decided, which is the part under test.
    """

    def __init__(self, hears_direction=True):
        self.said = []
        # A board that never acknowledges being told which way to turn. The
        # real driver answers False for that, having asked three times.
        self.hears_direction = hears_direction

    def set_motor_direction(self, index, direction):
        self.said.append(('direction', index, direction))
        return self.hears_direction

    def start(self, index):
        self.said.append(('start', index))
        return True

    def stop(self, index):
        self.said.append(('stop', index))
        return True


@pytest.fixture
def hands(stocked, monkeypatch):
    """The same bar with a driver that answers."""
    from bartendro import app

    monkeypatch.setattr(app, 'driver', HandStub(), raising=False)
    return stocked


# --- running a pump by hand ---------------------------------------------------
#
# The one pour on that page nobody counts: `drew` ignores a hand-run pump,
# because the machine cannot know how long the button was held. So a bottle
# emptied this way leaves a count saying it is full, and it is behind a switch.

def test_running_a_pump_by_hand_is_off_by_default(stocked):
    assert stocked.post('/ws/dispenser/1/on').status_code == 403
    assert stocked.post('/ws/dispenser/1/on/reverse').status_code == 403


def test_the_switch_is_what_opens_it(hands, options):
    """Enforced here and not only hidden on the screen: a button nobody can
    see is not a permission."""
    options.manual_pump_control = True

    assert hands.post('/ws/dispenser/1/on').status_code == 200
    assert hands.post('/ws/dispenser/1/on/reverse').status_code == 200


def test_stopping_one_is_never_refused(hands, options):
    """Whatever the switch says. Turning it off while a pump is running would
    otherwise leave a pump running and no way to stop it, and there is no
    reading of the setting under which that is what somebody meant."""
    options.manual_pump_control = True
    hands.post('/ws/dispenser/1/on')
    options.manual_pump_control = False

    assert hands.post('/ws/dispenser/1/off').status_code == 200


def test_the_measured_ones_are_not_behind_it(hands):
    """A test dispense knows its millilitres, so it is counted -- and stays
    available to whoever is working the bar. It is not refused with the switch
    off, which is the whole distinction."""
    assert hands.post('/ws/dispenser/1/test').status_code != 403


# --- which way it turns -------------------------------------------------------
#
# A board keeps the last direction it was given, and `off` leaves that
# forwards. So a direction packet that goes missing does not stop a pump: it
# runs the one that was asked for backwards forwards instead, quietly, back
# into the bottle. The machine's own log had eighteen of those packets timing
# out in three hours.

def _driver(monkeypatch, **kw):
    from bartendro import app

    stub = HandStub(**kw)
    monkeypatch.setattr(app, 'driver', stub, raising=False)
    return stub


def test_reverse_tells_the_pump_before_it_starts_it(hands, options, monkeypatch):
    from bartendro.router.driver import MOTOR_DIRECTION_BACKWARD

    options.manual_pump_control = True
    stub = _driver(monkeypatch)

    assert hands.post('/ws/dispenser/2/on/reverse').status_code == 200
    assert stub.said == [('direction', 1, MOTOR_DIRECTION_BACKWARD), ('start', 1)]


def test_a_pump_that_never_heard_the_direction_is_not_started(hands, options, monkeypatch):
    """The whole of the bug: starting anyway is a pump running the other way."""
    options.manual_pump_control = True
    stub = _driver(monkeypatch, hears_direction=False)

    res = hands.post('/ws/dispenser/2/on/reverse')

    assert res.status_code == 200
    assert res.get_json()['ok'] is False
    assert 'start' not in [said[0] for said in stub.said], "it turned anyway"


def test_the_same_guard_covers_forwards(hands, options, monkeypatch):
    """Forwards is the direction a board falls back to, so a lost packet there
    is usually harmless -- but "usually" is not a thing to start a motor on."""
    options.manual_pump_control = True
    stub = _driver(monkeypatch, hears_direction=False)

    assert hands.post('/ws/dispenser/2/on').get_json()['ok'] is False
    assert 'start' not in [said[0] for said in stub.said]


def test_the_direction_is_asked_more_than_once(monkeypatch):
    """One dropped packet on a noisy line should not decide anything, which is
    the rule the adopt ping already follows."""
    from bartendro.router import driver as driver_module

    bot = driver_module.RouterDriver.__new__(driver_module.RouterDriver)
    bot.software_only = False
    tries = []
    # Refuses twice and then answers, as a noisy line does.
    monkeypatch.setattr(bot, '_send_packet8',
                        lambda *a: tries.append(a) or len(tries) > 2, raising=False)

    assert bot.set_motor_direction(1, driver_module.MOTOR_DIRECTION_BACKWARD) is True
    assert len(tries) == 3


def test_a_pump_that_never_answers_is_reported_as_such(monkeypatch):
    from bartendro.router import driver as driver_module

    bot = driver_module.RouterDriver.__new__(driver_module.RouterDriver)
    bot.software_only = False
    tries = []
    monkeypatch.setattr(bot, '_send_packet8',
                        lambda *a: tries.append(a) and False, raising=False)

    assert bot.set_motor_direction(1, driver_module.MOTOR_DIRECTION_BACKWARD) is False
    assert len(tries) == driver_module.SET_DIRECTION_TRIES
