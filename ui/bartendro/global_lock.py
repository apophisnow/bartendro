#!/usr/bin/env python
"""One pour at a time, and the state the machine is in between them.

The lock is the only thing standing between two people pressing Pour and two
threads talking over each other on one serial bus, so what it does when there
is no uwsgi matters more than it looks.

It used to do nothing. `lock_bartendro` returned True unconditionally off
uwsgi, which was harmless for as long as uwsgi was how this ran: one worker,
one thread, requests serialised by the server whether or not anything asked
for it. `bartendro_server.py` is Flask's own server, and `app.run` defaults to
a thread per request -- so the day the machine stopped running under uwsgi,
every pour became concurrent and the guard against that became a no-op in the
same move. Nothing said so, because the failure needs two pours to overlap.

What that looked like: eleven pour requests wedged inside `make_drink` in one
process, one holding the bus while it waited on a reply another had already
read, ten more queued behind it on the bus lock, and a machine that had not
poured a drink in four hours with every pump LED lit.
"""

import threading

from bartendro import fsm
from bartendro.error import BartendroBusyError


class BartendroLock(object):
    def __init__(self, globals):
        self.globals = globals

    def __enter__(self):
        if not self.globals.lock_bartendro():
            raise BartendroBusyError("Bartendro is busy dispensing")

    def __exit__(self, type, value, traceback):
        self.globals.unlock_bartendro()


class BartendroGlobalLock(object):
    """The machine's state, and the lock that keeps two pours off one bus.

    One process with a thread per request, so an ordinary lock and an ordinary
    attribute are the whole of it. There was a second implementation of both
    in uwsgi's shared memory, for when this ran under uwsgi; it has not for
    years, and uwsgi is not a dependency.
    """

    def __init__(self):
        self.state = fsm.STATE_START
        # Not an RLock. A thread that takes this twice is a bug -- the four
        # callers are four separate entry points and none reaches another --
        # and an RLock would let it deadlock the bus instead of saying so.
        self.lock = threading.Lock()

    def lock_bartendro(self):
        """True if the machine is now this caller's, False if somebody has it.

        Without blocking: the answer to a second pour is "busy", said now, and
        not a queue of people holding glasses under a machine that will get to
        them.
        """
        return self.lock.acquire(blocking=False)

    def unlock_bartendro(self):
        """Let go. False for an unlock nobody locked.

        Releasing an open lock raises rather than returning, so the catch is
        the answer -- and it also covers losing a race between two releases.
        """
        try:
            self.lock.release()
        except RuntimeError:
            return False
        return True

    def get_state(self):
        return self.state

    def set_state(self, state):
        self.state = state
