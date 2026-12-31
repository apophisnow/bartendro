# -*- coding: utf-8 -*-
"""Claiming a machine that shipped without a password.

A fresh install has an administrator whose password_hash is null. That is not
an open door -- nothing can log into it -- it is an unclaimed machine, and
these are the endpoints that claim it.

The thing being replaced is a constant in the repository that was the admin
password on every Bartendro ever built. See `_seed_the_first_admin` in
alembic/versions/0001.
"""
import time

import pytest

from bartendro import app, db
from bartendro.model.user import User, ROLE_ADMIN, ROLE_STAFF
from bartendro.view.ws import setup as ws_setup


@pytest.fixture
def fresh(client):
    """A machine as it comes out of provisioning: an admin with no password."""
    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False
    ws_setup._claim.clear()

    admin = User('bartendro', ROLE_ADMIN, int(time.time()))
    db.session.add(admin)
    db.session.commit()

    yield client

    ws_setup._claim.clear()
    app.config['LOGIN_DISABLED'] = was_disabled


@pytest.fixture
def settled(fresh):
    """The same machine, once somebody has set it up."""
    fresh.post('/ws/setup/claim')
    fresh.post('/ws/setup', json={'name': 'karl', 'password': 'a real one'})
    fresh.delete('/ws/session')
    ws_setup._claim.clear()
    return fresh


def session(client):
    return client.get('/ws/session').get_json()


# --- what pending means ------------------------------------------------------

def test_a_fresh_machine_says_it_needs_setting_up(fresh):
    assert session(fresh)['setup_pending'] is True


def test_the_seeded_admin_cannot_be_logged_into(fresh):
    """A null hash is not an empty password. This is the whole reason the
    machine can ship without a credential at all."""
    for guess in ('', 'ingredientmeup', 'boozemeup', 'bartendro'):
        assert fresh.post('/ws/session',
                          json={'name': 'bartendro',
                                'password': guess}).status_code == 401, guess


def test_setting_a_password_is_what_ends_it(settled):
    assert session(settled)['setup_pending'] is False


def test_pending_is_asked_of_the_database_not_remembered(fresh):
    """No flag to leave in the wrong state -- the question is answered fresh
    each time, so a database restored from before setup is pending again."""
    fresh.post('/ws/setup/claim')
    fresh.post('/ws/setup', json={'name': 'karl', 'password': 'a real one'})
    assert ws_setup.setup_pending() is False

    db.session.query(User).filter_by(name='karl').one().set_password(None)
    db.session.commit()
    assert ws_setup.setup_pending() is True


def test_an_admin_with_no_password_is_what_counts_not_any_user(fresh):
    """Staff and guests do not settle the question: the machine needs somebody
    who can administer it."""
    hand = User('sam', ROLE_STAFF, int(time.time()))
    hand.set_password('pouring')
    db.session.add(hand)
    db.session.commit()

    assert ws_setup.setup_pending() is True


# --- setting it up -----------------------------------------------------------

@pytest.mark.parametrize("error", ["", "Cannot open I2C interface."])
def test_setup_names_the_admin_and_logs_them_in(fresh, monkeypatch, error):
    monkeypatch.setattr(app, "startup_err", error)
    fresh.post('/ws/setup/claim')
    res = fresh.post('/ws/setup', json={'name': 'karl', 'password': 'a real one'})

    assert res.status_code == 200
    body = res.get_json()
    assert body['authenticated'] is True
    assert body['user'] == 'karl'
    assert body['role'] == 'admin'
    assert body['setup_pending'] is False


def test_the_seeded_row_is_renamed_rather_than_replaced(fresh):
    """So anything already pointing at it keeps pointing at it."""
    was = db.session.query(User).filter_by(role=ROLE_ADMIN).one().id

    fresh.post('/ws/setup/claim')
    fresh.post('/ws/setup', json={'name': 'karl', 'password': 'a real one'})

    admins = db.session.query(User).filter_by(role=ROLE_ADMIN).all()
    assert len(admins) == 1
    assert admins[0].id == was
    assert admins[0].name == 'karl'


def test_the_password_it_sets_is_the_one_that_works(settled):
    assert settled.post('/ws/session',
                        json={'name': 'karl',
                              'password': 'a real one'}).status_code == 200


def test_a_name_and_a_password_are_both_required(fresh):
    fresh.post('/ws/setup/claim')
    assert fresh.post('/ws/setup',
                      json={'name': '  ', 'password': 'x'}).status_code == 409
    assert fresh.post('/ws/setup',
                      json={'name': 'karl', 'password': ''}).status_code == 409


def test_setup_closes_once_it_is_done(settled):
    """Not left open for a second caller to rename the administrator."""
    assert settled.post('/ws/setup/claim').status_code == 403
    assert settled.post('/ws/setup',
                        json={'name': 'nobody',
                              'password': 'mine'}).status_code == 403


# --- the race ----------------------------------------------------------------

def test_the_first_browser_claims_it(fresh):
    assert fresh.post('/ws/setup/claim').status_code == 200


def test_a_second_browser_is_told_to_wait(fresh):
    fresh.post('/ws/setup/claim')

    other = app.test_client()
    assert other.post('/ws/setup/claim').status_code == 409
    assert other.post('/ws/setup',
                      json={'name': 'nobody', 'password': 'mine'}).status_code == 409


def test_the_second_browser_can_see_that_it_is_taken(fresh):
    fresh.post('/ws/setup/claim')

    other = app.test_client()
    body = session(other)
    assert body['setup_pending'] is True
    assert body['setup_taken'] is True


def test_a_claim_lapses_so_a_closed_tab_does_not_brick_the_machine(fresh):
    fresh.post('/ws/setup/claim')
    ws_setup._claim['at'] -= ws_setup.CLAIM_SECONDS + 1

    other = app.test_client()
    assert other.post('/ws/setup/claim').status_code == 200


def test_the_holder_is_not_locked_out_by_its_own_claim(fresh):
    fresh.post('/ws/setup/claim')
    assert fresh.post('/ws/setup/claim').status_code == 200
