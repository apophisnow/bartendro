# -*- coding: utf-8 -*-
"""Nothing that makes the machine do something answers a GET.

A GET is the request a browser makes on its own. It is what a link does, what
an <img> does, and what happens when somebody opens a bookmark -- so a machine
that pours a drink on a GET can be made to pour one by a page it has never
heard of.

The session cookie is SameSite=Lax, which keeps it off a request another page
*made* but still sends it when somebody follows a link here. So a link is
enough, and this is the half of it that closing the cookie cannot close.

It was not hypothetical. `/ws/shots/<id>` poured a drink, `/ws/clean` ran a
cleaning cycle through every pump, `/ws/reset` reset the machine, and each of
the five liquid-level calibration endpoints wrote to a dispenser's EEPROM --
all of them on a GET, all of them reachable by an <a href> in a message.

Written as a sweep of the routing table rather than as a list, so an endpoint
added later is covered by a test nobody has to remember to extend.
"""
import pytest

from bartendro import app


#: Reads. Everything here answers a question and changes nothing, which is
#: exactly what a GET is for.
#:
#: Spelled out rather than inferred, because the whole point is that somebody
#: has to look at a new endpoint and say which it is. A name is not evidence:
#: `/ws/dispenser/<n>/ticks` reads a counter and `/ws/dispenser/<n>/test`
#: pours twenty millilitres, and they differ by one word.
READS = {
    '/ws/advisor',
    '/ws/bac',
    '/ws/bac/me',
    '/ws/dashboard',
    # Holds a stream open and says how many times the machine has been written
    # to, so a screen knows to read its own data again. Counts nothing and
    # changes nothing -- see bartendro/changes.py.
    '/ws/changes',
    '/ws/debug',
    '/ws/devices',
    '/ws/dispensers',
    '/ws/display-options',
    '/ws/download/bartendro.db',
    '/ws/drinks',
    # Says where the machine sends mail from, and whether a password is set --
    # never what it is. Sending anything is POST /ws/email/test.
    '/ws/email',
    '/ws/vessel-types',
    # One listing for one table, picked over by `?scope=`: the glassware, the
    # pumps, the shelf. It was two routes reading two halves of the same rows
    # and they are one now, which is why this appears once where it used to
    # appear twice.
    '/ws/vessels',
    # Says whether the picture at an address was cut from a larger one, and
    # where that one is. Looks in the image store and writes nothing.
    '/ws/image/original',
    '/ws/ingredients',
    '/ws/liquidlevel',
    '/ws/network',
    '/ws/network/result',
    # Asks the radio what it can hear and answers with a list. It changes
    # nothing about what the machine is joined to; that is POST /ws/network.
    '/ws/network/scan',
    '/ws/options',
    '/ws/pours',
    '/ws/pours/me',
    '/ws/reports/pours',
    '/ws/scans',
    '/ws/session',
    '/ws/shots',
    '/ws/sounds',
    '/ws/status',
    '/ws/styles',
    '/ws/tags',
    # Says what the machine is reading tags with. Opens nothing and grabs
    # nothing: the reading thread holds the device, and this only reports.
    '/ws/tags/reader',
    '/ws/trending',
    '/ws/users',
    '/ws/users/me',
    '/ws/dispenser/<int:disp>/ticks',
}


def ws_rules():
    return [r for r in app.url_map.iter_rules()
            if str(r.rule).startswith('/ws/')]


def test_every_ws_endpoint_is_one_or_the_other(client):
    """A new endpoint fails this until somebody has said which it is."""
    unclassified = sorted(str(r.rule) for r in ws_rules()
                          if 'GET' in r.methods and str(r.rule) not in READS)
    assert unclassified == [], (
        "These answer a GET and are not listed as reads. If one of them makes "
        "the machine do something, give it methods=['POST']; if it only "
        "answers a question, add it to READS.")


def test_nothing_in_the_reads_list_has_gone_missing(client):
    """The other direction: a read that was renamed or removed leaves a line
    here claiming something about an endpoint nobody has."""
    live = {str(r.rule) for r in ws_rules()}
    assert sorted(READS - live) == []


@pytest.mark.parametrize('path', [
    '/ws/shots/1',
    '/ws/clean',
    '/ws/clean/left',
    '/ws/clean/right',
    '/ws/reset',
    '/ws/test',
    '/ws/checklevels',
    '/ws/dispenser/1/on',
    '/ws/dispenser/1/on/reverse',
    '/ws/dispenser/1/off',
    '/ws/dispenser/1/test',
    # Stocking a pump. Unloading in particular throws an untagged bottle away,
    # which is a thing somebody should not be able to do to a bar by sending
    # its tablet a link.
    '/ws/dispenser/1/load',
    '/ws/dispenser/1/unload',
    '/ws/liquidlevel/test/0',
    '/ws/liquidlevel/out/0/set',
    '/ws/liquidlevel/low/0/set',
    '/ws/liquidlevel/out/all/set',
    '/ws/liquidlevel/low/all/set',
])
def test_a_link_cannot_work_the_machine(client, path):
    """Named one by one as well as swept above, because these are the ones it
    was actually possible to do by sending somebody a link."""
    assert client.get(path).status_code == 405


def test_nothing_under_ws_is_worth_keeping(client):
    """These answer questions about what is standing on the machine right now,
    and every one of them is wrong the moment anybody touches the bar. Without
    a header a browser has no Last-Modified or ETag to revalidate against and
    is left to guess -- and guessing wrong looks like a screen that has stopped
    working, since the write lands and the row above it does not move."""
    for path in ('/ws/dispensers', '/ws/drinks', '/ws/session'):
        said = client.get(path)
        assert said.headers.get('Cache-Control') == 'no-store', path


def test_a_stream_that_sets_its_own_keeps_it(client):
    """setdefault, not assignment: the scan stream asks for no-cache because
    an event stream has to stay open, and no-store would be a different
    instruction than the one it chose."""
    from bartendro import app

    with app.test_request_context('/ws/scans'):
        said = app.make_response('')
        said.headers['Cache-Control'] = 'no-cache'
        said = app.process_response(said)

    assert said.headers['Cache-Control'] == 'no-cache'
