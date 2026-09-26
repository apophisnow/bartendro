# -*- coding: utf-8 -*-
"""A Bartendro with no hardware, no login, and a database of its own.

The app resolves its database when it is imported, and Flask-SQLAlchemy then
builds one engine and keeps it. So the database has to be chosen before the
import rather than adjusted afterwards -- a fixture that sets the config later
is already too late, and create_all/drop_all would run against the real one.
"""
import os
import tempfile
from types import SimpleNamespace

import pytest

# Both must precede the import: the router picks its driver from the first and
# the engine is built from the second.
os.environ.setdefault('BARTENDRO_SOFTWARE_ONLY', '1')
SANDBOX = tempfile.mkdtemp(prefix='bartendro-tests-')
os.environ['BARTENDRO_DATABASE_URI'] = 'sqlite:///%s/test.db' % SANDBOX


@pytest.fixture
def client():
    from bartendro import app, db

    app.config['LOGIN_DISABLED'] = True
    # WTF_CSRF_ENABLED was turned off here, which implied there was something
    # to turn off. Flask-WTF is not a dependency and never has been: the
    # setting was read by nothing, and switching off a protection that does not
    # exist is worse than not having it, because it reads like a decision.
    # bartendro_server.py sets this at boot; before_request reads it on every
    # request, so without it every route raises.
    app.startup_err = None

    with app.app_context():
        # Belt and braces. Dropping tables is destructive and irreversible, and
        # the file it would do it to is decided far from here.
        url = str(db.engine.url)
        assert SANDBOX in url, 'tests would have written to %s' % url

        db.drop_all()
        db.create_all()
        try:
            yield app.test_client()
        finally:
            db.session.remove()


@pytest.fixture
def tree(client):
    """The two shapes the substitution rules turn on.

    Whiskey holds bourbons and a rye, so asking for whiskey reaches any of
    them. Vodka holds plain vodkas and a citrus vodka whose edge is cut: still
    a vodka, but a recipe asking for plain vodka did not ask for the flavour.
    """
    from bartendro import db
    from bartendro.model.ingredient import Ingredient

    def add(id, name, parent=None, rank=0, substitutes=True):
        row = Ingredient(name=name, desc='')
        row.id = id
        row.parent_id = parent
        row.substitute_rank = rank
        row.can_substitute = substitutes
        db.session.add(row)

    add(1, 'Whiskey')
    add(2, 'Bourbon', parent=1)
    add(3, 'Eagle Rare', parent=2, rank=1)
    add(4, 'Buffalo Trace', parent=2, rank=0)
    add(5, 'Rye', parent=1)
    add(10, 'Vodka')
    add(11, "Tito's", parent=10)
    add(12, 'Citrus Vodka', parent=10, substitutes=False)
    add(13, 'Absolut Citron', parent=12)
    db.session.commit()

    return client


@pytest.fixture
def options(monkeypatch):
    """The settings the request handlers read, with test-friendly defaults.

    Normally built by load_options at boot from the option table. Only the keys
    the code under test actually reaches for are here; anything missing raises
    rather than silently defaulting, which is how a handler quietly depending
    on a new setting gets noticed.
    """
    values = SimpleNamespace(
        use_liquid_level_sensors=True,
        must_login_to_dispense=False,
        wall_shows_names=True,
        max_ingredient_ml=0,
        drink_size=120,
        shot_size=44,
        test_dispense_ml=20,
        turbo_mode=False,
        bac_cutoff=0,
    )
    monkeypatch.setattr(__import__('bartendro').app, 'options', values, raising=False)
    return values


@pytest.fixture
def globals_stub(monkeypatch):
    """Machine state, without the state machine."""
    from bartendro import app

    state = SimpleNamespace(value=0)
    monkeypatch.setattr(app, 'globals', SimpleNamespace(
        get_state=lambda: state.value,
        set_state=lambda v: setattr(state, 'value', v),
        # Pouring takes the machine lock; nothing here competes for it.
        lock_bartendro=lambda: True,
        unlock_bartendro=lambda: None,
    ), raising=False)
    return state


class FakeDriver(object):
    """A chain of pumps with no hardware behind it.

    `missing` holds the zero-based positions that answered nothing, which is
    what an unplugged pump looks like: the chain keeps its numbering and one
    position in the middle of it is simply empty.
    """

    def __init__(self, count, missing=()):
        self._count = count
        self._missing = set(missing)
        self.directions = []
        self.faulted = set()
        self.shown = {}
        self.showed_patterns = 0

    def mark_faulted(self, dispenser, why):
        if dispenser in self.faulted:
            return False
        self.faulted.add(dispenser)
        return True

    def clear_fault(self, dispenser):
        if dispenser not in self.faulted:
            return False
        self.faulted.discard(dispenser)
        return True

    def is_faulted(self, dispenser):
        return dispenser in self.faulted

    def show_dispenser(self, dispenser, colour):
        self.shown[dispenser] = colour
        return True

    def show_patterns(self):
        self.showed_patterns += 1
        return True

    def count(self):
        return self._count

    def found(self):
        return self._count - len(self._missing)

    def has_dispenser(self, dispenser):
        return 0 <= dispenser < self._count and dispenser not in self._missing

    def led_dispense(self):
        pass

    def set_motor_direction(self, dispenser, direction):
        # True, as the real one answers when the board acknowledges. A stub
        # that returns None reads as a pump that never heard, and callers now
        # refuse to start one of those.
        self.directions.append(dispenser)
        return True
