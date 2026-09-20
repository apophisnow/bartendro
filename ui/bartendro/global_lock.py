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

try:
    import uwsgi
    have_uwsgi = True
except ImportError:
    have_uwsgi = False


class BartendroLock(object):
    def __init__(self, globals):
        self.globals = globals

    def __enter__(self):
        if not self.globals.lock_bartendro():
            raise BartendroBusyError("Bartendro is busy dispensing")

    def __exit__(self, type, value, traceback):
        self.globals.unlock_bartendro()


class BartendroGlobalLock(object):
    '''This class manages the few global settings that Bartendro needs including a global state and
       a global Bartendro lock to prevent concurrent access to the hardware'''

    def __init__(self):
        self.state = fsm.STATE_START
        # Not an RLock. A thread that takes this twice is a bug -- the four
        # callers are four separate entry points and none reaches another --
        # and an RLock would let it deadlock the bus instead of saying so.
        self.lock = threading.Lock()

    def lock_bartendro(self):
        """Call this function before making a drink or doing anything that where two users' action may conflict.
           This function will return True if the lock was granted, of False is someone else has already locked
           Bartendro."""

        # Off uwsgi this is one process with a thread per request, so an
        # ordinary lock is the whole of what is needed. Without blocking: the
        # answer to a second pour is "busy", said now, and not a queue of
        # people holding glasses under a machine that will get to them.
        if not have_uwsgi:
            return self.lock.acquire(blocking=False)

        uwsgi.lock()
        is_locked = uwsgi.sharedarea_read8(0, 0)
        if is_locked:
            uwsgi.unlock()
            return False
        uwsgi.sharedarea_write8(0, 0, 1)
        uwsgi.unlock()

        return True

    def unlock_bartendro(self):
        """Call this function when you've previously locked bartendro and now you want to unlock it."""

        # False for an unlock nobody locked, matching what the uwsgi path
        # answers below. Releasing an open lock raises rather than returning,
        # so the check is the answer and the catch is for losing the race
        # between the two lines.
        if not have_uwsgi:
            try:
                self.lock.release()
            except RuntimeError:
                return False
            return True

        uwsgi.lock()
        is_locked = uwsgi.sharedarea_read8(0, 0)
        if not is_locked:
            uwsgi.unlock()
            return False
        uwsgi.sharedarea_write8(0, 0, 0)
        uwsgi.unlock()

        return True

    def get_state(self):
        '''Get the current state of Bartendro'''

        # If we're not running inside uwsgi, then we can't keep global state
        if not have_uwsgi:
            return self.state

        uwsgi.lock()
        state = uwsgi.sharedarea_read8(0, 1)
        uwsgi.unlock()

        return state

    def set_state(self, state):
        """Set the current state of Bartendro"""

        # If we're not running inside uwsgi, then don't try to use the lock
        if not have_uwsgi: 
            self.state = state
            return

        uwsgi.lock()
        uwsgi.sharedarea_write8(0, 1, state)
        uwsgi.unlock()

        return True
