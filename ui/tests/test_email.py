# -*- coding: utf-8 -*-
"""Sending mail, and the two things worth saying.

A drinks robot runs unattended in the corner of a room, which is exactly why
it has things to say that nobody is there to hear. The gin has gone. Somebody
gave an address and would like to know what they had.

Nothing here opens a socket. What is worth testing about an email is who it
went to, what it says, and -- most of all -- when it is not sent: a pour must
never wait on somebody's mail provider, and a machine with no server
configured must go on pouring drinks as though none of this existed.
"""
import time

import pytest

from bartendro import app, db, mail
from bartendro.model.user import User, ROLE_ADMIN, ROLE_GUEST


@pytest.fixture
def post(monkeypatch):
    """Every message the machine tried to send, instead of sending it.

    Both doors, and `send_quietly` deliberately made synchronous here. In
    service it hands the message to a thread and returns, which is the whole
    point of it -- a pump must not wait on somebody's mail provider -- and a
    test that asserts on an outbox a thread is still filling is a test that
    passes most of the time.
    """
    outbox = []

    def pretend(to, subject, body):
        outbox.append({'to': to, 'subject': subject, 'body': body})

    monkeypatch.setattr(mail, 'send', pretend)
    monkeypatch.setattr(mail, 'send_quietly',
                        lambda *args: pretend(*args) if mail.configured()
                        else None)
    return outbox


@pytest.fixture
def configured(options):
    """A machine that has been told where to send mail."""
    options.smtp_host = 'smtp.example.com'
    options.smtp_port = 587
    options.smtp_security = 'starttls'
    options.smtp_username = 'bar@example.com'
    options.smtp_password = 'hunter2'
    options.smtp_from = ''
    options.smtp_notify = 'boss@example.com'
    options.machine_name = 'The Wet Bandit'
    return options


# --- is it on at all? ---------------------------------------------------------

def test_a_machine_with_no_server_sends_nothing(client, options):
    options.smtp_host = ''
    assert not mail.configured()


def test_the_host_alone_switches_it_on(client, configured):
    """Asking for four fields before anything can be sent is how a feature
    gets left switched off by accident."""
    assert mail.configured()


def test_the_from_address_falls_back_to_the_username(client, configured):
    """Which for most providers is the address they will accept anyway."""
    assert mail.sender() == 'bar@example.com'

    configured.smtp_from = 'bar@bandit.example'
    assert mail.sender() == 'bar@bandit.example'


def test_a_message_says_which_bar_it_came_from(client, configured):
    """A notice in an inbox should say that before it is opened."""
    message = mail.build('boss@example.com', 'Hello', 'Body')
    assert message['From'] == 'The Wet Bandit <bar@example.com>'
    assert message['To'] == 'boss@example.com'


def test_sending_with_nowhere_to_send_is_refused_rather_than_attempted(
        client, options):
    options.smtp_host = ''
    with pytest.raises(mail.NotConfigured):
        mail.send('somebody@example.com', 'Hello', 'Body')


def test_a_machine_that_cannot_say_who_it_is_does_not_send(client, configured):
    """Mail from nobody is mail nobody receives."""
    configured.smtp_username = ''
    configured.smtp_from = ''
    with pytest.raises(mail.NotConfigured):
        mail.send('somebody@example.com', 'Hello', 'Body')


# --- the notice nobody is there to see ----------------------------------------

def _pump(level_state=1, name='Gin'):
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.ingredient import Ingredient

    gin = Ingredient(name=name, desc='')
    db.session.add(gin)
    db.session.flush()
    pump = Dispenser(gin)
    pump.level_state = level_state
    db.session.add(pump)
    db.session.commit()
    return pump


def test_a_bottle_running_low_is_worth_an_email(client, configured, post):
    from bartendro import levels

    pump = _pump(level_state=levels.LEVEL_OK)
    pump.level_state = levels.LEVEL_LOW
    levels.announce(pump, levels.LEVEL_OK)

    assert len(post) == 1
    assert post[0]['to'] == 'boss@example.com'
    assert 'Gin' in post[0]['subject'] and 'low' in post[0]['subject']


def test_a_bottle_that_has_not_changed_is_not_worth_one(client, configured,
                                                        post):
    """A pump that is still low after the next pour is still low, and a bar
    told so after every drink stops reading any of them."""
    from bartendro import levels

    pump = _pump(level_state=levels.LEVEL_LOW)
    levels.announce(pump, levels.LEVEL_LOW)

    assert post == []


def test_a_bottle_coming_back_is_not_news(client, configured, post):
    """Somebody has just refilled it, which they know, because they did it."""
    from bartendro import levels

    pump = _pump(level_state=levels.LEVEL_OK)
    levels.announce(pump, levels.LEVEL_OUT)

    assert post == []


def test_a_bar_that_did_not_ask_is_not_emailed(client, configured, post):
    from bartendro import levels

    configured.smtp_notify = ''
    pump = _pump(level_state=levels.LEVEL_OUT)
    levels.announce(pump, levels.LEVEL_OK)

    assert post == []


def test_pouring_from_a_machine_with_no_mail_server_still_works(client,
                                                               options, post):
    """The whole of what a bar with no SMTP settings should notice."""
    from bartendro import levels

    options.smtp_host = ''
    options.smtp_notify = ''
    pump = _pump(level_state=levels.LEVEL_OUT)
    levels.announce(pump, levels.LEVEL_OK)

    assert post == []


# --- what a guest can ask for -------------------------------------------------

@pytest.fixture
def drinker(client):
    """Somebody logged in, with an address and an evening behind them."""
    from bartendro.model.pour import Pour

    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False

    boss = User('karl', ROLE_ADMIN, 0)
    boss.set_password('boozemeup')
    sam = User('sam', ROLE_GUEST, 0)
    sam.email = 'sam@example.com'
    sam.set_password('glasses')
    db.session.add_all([boss, sam])
    db.session.commit()

    now = int(time.time())
    for name, ml in (('Negroni', 90), ('Martini', 120)):
        db.session.add(Pour(time=now - 600, drink_name=name, size_ml=ml,
                            user_id=sam.id))
    db.session.commit()

    client.post('/ws/session', json={'name': 'sam', 'password': 'glasses'})
    yield client
    app.config['LOGIN_DISABLED'] = was_disabled


def receipt(client):
    return client.post('/ws/users/me/receipt', json={})


def test_a_guest_can_have_their_evening_sent_to_them(drinker, configured, post):
    res = receipt(drinker)
    assert res.status_code == 200 and res.get_json()['ok'] is True

    assert post[0]['to'] == 'sam@example.com'
    assert 'Negroni' in post[0]['body'] and 'Martini' in post[0]['body']


def test_it_says_what_it_is_and_is_not(drinker, configured, post):
    """Somebody will otherwise read the list as a measure of what they drank,
    which is the one thing a pour log is not."""
    receipt(drinker)
    assert 'not a measure of what you drank' in post[0]['body']


def test_it_carries_no_prices(drinker, configured, post):
    """What it cost the bar is the bar's business."""
    receipt(drinker)
    assert '$' not in post[0]['body'] and 'cost' not in post[0]['body'].lower()


def test_somebody_with_no_address_is_told_rather_than_failed(drinker,
                                                             configured, post):
    from bartendro.model.user import User as U

    db.session.query(U).filter_by(name='sam').one().email = ''
    db.session.commit()

    res = receipt(drinker)
    assert res.status_code == 200
    assert res.get_json()['ok'] is False
    assert post == []


def test_a_bar_with_no_mail_server_says_so(drinker, options, post):
    options.smtp_host = ''
    body = receipt(drinker).get_json()
    assert body['ok'] is False and 'mail server' in body['message']


def test_nobody_gets_anybody_elses(drinker, configured, post):
    """Nothing here takes a user id, which is the point: /ws/users/<id>/receipt
    would be an address anybody could aim at anybody."""
    drinker.delete('/ws/session')
    assert receipt(drinker).status_code == 401
    assert post == []


# --- the settings page --------------------------------------------------------

def _as_admin(client):
    client.post('/ws/session', json={'name': 'karl', 'password': 'boozemeup'})
    return client


def test_the_password_never_comes_back(drinker, configured):
    """Same rule as the wifi passwords: the settings page shows a placeholder
    from `password_set` and is never told the secret itself."""
    drinker.delete('/ws/session')
    body = _as_admin(drinker).get('/ws/email').get_json()

    assert body['password_set'] is True
    assert 'hunter2' not in str(body)
    assert 'password' not in set(body) - {'password_set'}


def test_the_settings_are_the_administrators_business(drinker, configured):
    assert drinker.get('/ws/email').status_code == 403


def test_a_blank_password_leaves_the_stored_one_alone(drinker, configured):
    """The machine never sends the current one back, so blank means untouched
    rather than deliberately emptied."""
    drinker.delete('/ws/session')
    _as_admin(drinker).post('/ws/email', json={'host': 'smtp.elsewhere.com'})

    assert app.options.smtp_password == 'hunter2'
    assert app.options.smtp_host == 'smtp.elsewhere.com'


def test_clearing_a_password_says_so_out_loud(drinker, configured):
    drinker.delete('/ws/session')
    body = _as_admin(drinker).post('/ws/email',
                                   json={'clear_password': True}).get_json()

    assert body['password_set'] is False


def test_a_port_out_of_range_is_refused(drinker, configured):
    drinker.delete('/ws/session')
    assert _as_admin(drinker).post('/ws/email',
                                   json={'port': 0}).status_code == 400


def test_the_test_button_says_what_went_wrong(drinker, options):
    """Four fields each individually plausible and wrong together is the whole
    failure mode this page exists to catch."""
    options.smtp_host = ''
    options.smtp_notify = ''
    drinker.delete('/ws/session')
    body = _as_admin(drinker).post('/ws/email/test',
                                   json={'to': 'boss@example.com'}).get_json()

    assert body['ok'] is False and body['message']
