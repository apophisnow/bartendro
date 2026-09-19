# -*- coding: utf-8 -*-
"""Telling the screens that are not the one somebody is standing at.

Every screen reads what it shows once and then holds it, so until this existed
a write made anywhere was invisible everywhere else: the operator uploaded a
background or turned a switch, their own page re-read and looked right, and the
menu on the counter and the board on the wall went on drawing the old machine
until somebody walked over to each of them.
"""
import json
import threading
import time

import pytest

from bartendro import changes


def frames(response, count):
    """The first `count` frames off a stream, then hang up.

    A test client gives the stream back as an iterator of chunks. Reading past
    what has been written would block on the heartbeat, so every test says how
    much it expects.
    """
    out = []
    body = response.response
    try:
        for chunk in body:
            out.append(chunk.decode('utf-8'))
            if len(out) >= count:
                break
    finally:
        body.close()
    return out


def payload(frame):
    for line in frame.splitlines():
        if line.startswith('data: '):
            return json.loads(line[len('data: '):])
    raise AssertionError("no data in %r" % frame)


# --- the count itself --------------------------------------------------------

def test_a_write_moves_the_count(client, options):
    before = client.get('/ws/status').get_json()['revision']
    client.post('/ws/options', json={'options': {'card_opacity': 70},
                                     'logout': False})
    assert client.get('/ws/status').get_json()['revision'] != before


def test_a_read_does_not(client, options):
    """Or a screen would re-read on a loop, reading being what moves it."""
    client.get('/ws/drinks')
    before = client.get('/ws/status').get_json()['revision']
    client.get('/ws/display-options')
    client.get('/ws/drinks')
    assert client.get('/ws/status').get_json()['revision'] == before


def test_a_refusal_does_not(client, options):
    """It changed nothing. Five screens re-reading because somebody typed a
    bad password is noise, and noise is what a bar stops believing."""
    before = client.get('/ws/status').get_json()['revision']
    refused = client.post('/ws/session', json={'name': 'nobody',
                                               'password': 'wrong'})
    assert refused.status_code >= 400
    assert client.get('/ws/status').get_json()['revision'] == before


def test_it_moves_for_a_write_nobody_thought_about(client, options):
    """The point of doing this in the response hook rather than in each
    endpoint. Nothing about pouring a drink knows this mechanism exists."""
    before = changes.revision()
    client.delete('/ws/session')
    assert changes.revision() != before


# --- the stream --------------------------------------------------------------

def test_the_stream_says_where_the_count_stands(client, options):
    """Before anything has happened, so a screen that has just connected knows
    which number the data it is holding goes with."""
    first = frames(client.get('/ws/changes'), 1)[0]
    assert 'event: ready' in first
    assert payload(first)['revision'] == changes.revision()


def test_a_screen_that_missed_one_is_told_at_once(client, options):
    """The case this has to get right: a tablet whose wifi came and went
    during a change nobody is going to make again. EventSource sends the last
    id it saw when it reconnects by itself."""
    changes.bump()
    stale = changes.revision() - 1

    got = frames(client.get('/ws/changes',
                            headers={'Last-Event-ID': str(stale)}), 2)
    assert 'event: change' in got[1]
    assert payload(got[1])['revision'] == changes.revision()


def test_a_restart_counts_as_a_change(client, options):
    """The count lives in memory, so a machine that restarted is at 1 while
    the screen still holds 37. Different is what matters, not larger -- a
    screen that treated only an increase as news would sit there forever."""
    got = frames(client.get('/ws/changes', headers={'Last-Event-ID': '37'}), 2)
    assert payload(got[1])['revision'] == changes.revision()


def test_a_screen_holding_the_current_number_is_told_nothing_yet(
        client, options, monkeypatch):
    """It is up to date. What it gets is the heartbeat, which is how a write
    to a browser that has gone away eventually fails."""
    # The real one is twenty seconds, which is right on a bar and no way to
    # spend a fifth of a test suite.
    monkeypatch.setattr(changes, 'HEARTBEAT_SECONDS', 0.1)
    now = str(changes.revision())
    with_current = client.get('/ws/changes', headers={'Last-Event-ID': now})
    got = frames(with_current, 2)
    assert got[1].startswith(':'), got[1]


def test_a_write_reaches_a_stream_that_is_already_open(client, options):
    """The whole mechanism in one test: a screen is listening, somebody writes
    somewhere else, and the screen hears about it without asking."""
    stream = client.get('/ws/changes')
    body = stream.response
    assert 'event: ready' in next(body).decode('utf-8')

    def write():
        # Far enough behind the read that the stream is certainly waiting.
        time.sleep(0.1)
        changes.bump()

    writer = threading.Thread(target=write)
    writer.start()
    try:
        frame = next(body).decode('utf-8')
    finally:
        writer.join()
        body.close()

    assert 'event: change' in frame
    assert payload(frame)['revision'] == changes.revision()


def test_the_stream_says_which_revision_each_frame_is(client, options):
    """The id is what a browser sends back as Last-Event-ID, so without it the
    reconnect above has nothing to resume from."""
    changes.bump()
    one_behind = str(changes.revision() - 1)
    got = frames(client.get('/ws/changes',
                            headers={'Last-Event-ID': one_behind}), 2)
    assert got[1].startswith('id: %d\n' % changes.revision())


# --- what it is allowed to say -----------------------------------------------

def test_it_is_open_like_the_status_it_backs_up(client, options):
    """The screen this exists for is the menu on the counter, which is not
    logged into anything. It carries a count of writes and nothing else: that
    the bar is busy, and not one thing about what anybody poured."""
    got = frames(client.get('/ws/changes'), 1)[0]
    assert set(payload(got)) == {'revision'}


@pytest.mark.parametrize('waiting', [0.05])
def test_waiting_gives_the_number_back_when_nothing_happens(waiting):
    """Straight at the module: a caller that gets back what it passed in knows
    it timed out, which is what the heartbeat is."""
    now = changes.revision()
    started = time.monotonic()
    assert changes.wait(now, timeout=waiting) == now
    assert time.monotonic() - started >= waiting
