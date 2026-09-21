# -*- coding: utf-8 -*-
"""Which build of the browser app the machine is serving.

A deploy replaces the files and restarts the server, and every screen in the
building goes on running whatever it loaded into memory. The machine says
which build it would hand out now, on the status poll every screen already
makes, and a screen that sees a different answer from the one it started with
reloads itself.
"""
import os

import pytest

from bartendro import build


@pytest.fixture
def shell(tmp_path, monkeypatch):
    """An app shell where a deployed one would be."""
    path = tmp_path / "index.html"
    path.write_text('<script src="/assets/index-aaaa1111.js"></script>')
    monkeypatch.setattr(build, 'SHELL', str(path))
    monkeypatch.setattr(build, '_cached', {'stamp': None, 'id': ''})
    return path


def test_a_machine_serving_an_app_says_which_one(shell):
    assert len(build.app_build()) == 8


def test_the_same_files_answer_the_same_thing(shell):
    """Or every poll would look like a new build and every screen would
    reload itself into a loop."""
    assert build.app_build() == build.app_build()


def test_a_new_build_answers_differently(shell):
    """The whole point: the bundle's name is in the shell, so the shell
    changes when and only when the front end does."""
    was = build.app_build()

    shell.write_text('<script src="/assets/index-bbbb2222.js"></script>')
    # A write inside the same nanosecond would leave the mtime alone, which is
    # the cache key; nothing on a real machine deploys twice that fast.
    os.utime(str(shell), ns=(0, 0))

    assert build.app_build() != was


def test_a_machine_with_no_built_app_has_no_opinion(tmp_path, monkeypatch):
    """Which is development, where vite serves the app and replaces modules in
    place. A screen that reloaded itself there would fight the thing that
    already works."""
    monkeypatch.setattr(build, 'SHELL', str(tmp_path / "nothing.html"))
    monkeypatch.setattr(build, '_cached', {'stamp': None, 'id': ''})

    assert build.app_build() == ''


def test_the_status_poll_carries_it(client, shell):
    """Where every screen already looks, rather than on an endpoint of its own
    that a screen would have to remember to ask."""
    res = client.get('/ws/status')

    assert res.status_code == 200
    assert res.json['build'] == build.app_build()


def test_a_machine_that_failed_to_start_says_nothing_about_builds(client, shell, monkeypatch):
    """And screens stay where they are, which is the right answer.

    A startup failure is answered by the hook in bartendro/__init__, before
    any handler runs, with a 503 the browser treats as the machine being away.
    So a screen cannot learn about a new build while the machine is in that
    state -- and does not need to: whatever fixes a machine that will not
    start restarts it, and the screens catch up on the first status that
    comes back.
    """
    from bartendro import app

    monkeypatch.setattr(app, 'startup_err', 'the pumps are not answering',
                        raising=False)

    res = client.get('/ws/status')

    assert res.status_code == 503
    assert 'build' not in res.json
