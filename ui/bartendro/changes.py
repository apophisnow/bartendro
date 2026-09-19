# -*- coding: utf-8 -*-
"""One number saying how many times anything has changed.

Every screen fetches what it shows once, on load, and there is no store and no
query cache behind them -- so a write made anywhere was invisible everywhere
else until somebody walked over and reloaded the page. That is fine on the
tablet the operator is holding, which re-reads after its own writes, and no use
at all on the five screens that are not: the menu on the counter, the board on
the wall, the second tablet a bartender left on the shelf.

So this counts writes, and nothing else. A screen is told the number when it
loads, watches for it to move -- over /ws/changes, and on the /ws/status poll
it is already making -- and reads its own data again when it does. What
changed is deliberately not said: the alternative is a topic per kind of thing
and a decision, at every write, about which topics it touches, which is a
decision somebody eventually gets wrong. A screen re-reading what it already
knows how to read costs one request and cannot be wrong.

In memory, because it describes this process and nothing else needs to survive
a restart. A restart resets it to zero, a screen holding 37 sees 1, and the two
disagree -- so it re-reads once, which is exactly right for a screen that has
just been disconnected from a machine that went away.

A condition rather than a queue per listener, as the tag hub in scanner.py
uses: a scan is a fact that only makes sense once, so missing one matters,
while a screen that slept through four bumps wants the current number and not
the four. There is nothing to subscribe to and nothing to clean up after a
browser that has gone away.
"""

import threading

#: How often to send a comment down an idle stream. Long enough not to be
#: chatter, short enough to stay under a proxy's read timeout and to notice a
#: browser that has gone away. Same reasoning, and same value, as the scan
#: stream's own heartbeat.
HEARTBEAT_SECONDS = 20

_moved = threading.Condition()
_revision = 0


def revision():
    """Where the count stands now."""
    with _moved:
        return _revision


def bump():
    """Something was written. Returns the new count."""
    global _revision
    with _moved:
        _revision += 1
        _moved.notify_all()
        return _revision


def wait(since, timeout=None):
    """Block until the count is something other than `since`.

    Returns the count either way, so a caller that gets back what it passed in
    knows it timed out. Any difference counts, not only an increase: a machine
    that has restarted counts from zero again, and a screen still holding the
    number from before the restart has to hear about it.

    The default is read here rather than bound as an argument default, so a
    test can shorten the heartbeat without waiting twenty seconds for it.
    """
    with _moved:
        if _revision != since:
            return _revision
        _moved.wait(HEARTBEAT_SECONDS if timeout is None else timeout)
        return _revision
