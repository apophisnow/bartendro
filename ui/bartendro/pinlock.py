# -*- coding: utf-8 -*-
"""Shutting the door on somebody guessing a PIN.

A four-digit PIN is ten thousand guesses, and a wristband left on the bar is
an unlimited number of attempts at whoever's band it is. The tag says who; the
PIN is the only part that proves it, so the only thing standing between a
found band and a staff login is how fast the guesses can be made.

Three tries, then a wait that doubles. The numbers are chosen to be invisible
to somebody who mistyped and ruinous to somebody working through the range:
thirty seconds after three wrong is nothing to a bartender who fumbled, and
turns ten thousand guesses into something nobody finishes in an evening.

Held in memory rather than on the user row. It is transient -- it describes
the last few seconds, not the person -- and the way around it is to restart
the machine, which needs either the login this protects or a hand on the plug.
Somebody with a hand on the plug has the SD card too, and no column was going
to help with that.
"""

import threading

#: Wrong PINs before the door shuts at all. Enough for a fumble on a tablet
#: keypad behind a bar, which is what almost every wrong PIN is.
ALLOWED = 3
#: The first wait, in seconds, and the ceiling it doubles towards. Five
#: minutes is long enough that guessing is hopeless and short enough that a
#: bartender locked out by a colleague's mistake is not stuck for the evening.
FIRST_WAIT = 30
MAX_WAIT = 300


def wait_after(failures):
    """How long to refuse, having been given this many wrong PINs.

    Pure, so the escalation can be read and tested without waiting for it.
    """
    if failures <= ALLOWED:
        return 0
    return min(FIRST_WAIT * (2 ** (failures - ALLOWED - 1)), MAX_WAIT)


class Throttle(object):
    """How long each person has to wait before their PIN is worth trying.

    Keyed by user, not by band or by browser: the thing being protected is the
    account, and somebody with two bands or two tablets is still one door.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._failures = {}
        self._until = {}

    def blocked_for(self, user_id, now):
        """Seconds still to wait, or 0 when the PIN may be tried."""
        with self._lock:
            return max(0, int(self._until.get(user_id, 0) - now))

    def failed(self, user_id, now):
        """Record a wrong PIN. Returns the seconds to wait from here."""
        with self._lock:
            failures = self._failures.get(user_id, 0) + 1
            self._failures[user_id] = failures
            wait = wait_after(failures)
            if wait:
                self._until[user_id] = now + wait
            return wait

    def passed(self, user_id):
        """The right PIN. Forget everything that came before it."""
        with self._lock:
            self._failures.pop(user_id, None)
            self._until.pop(user_id, None)


#: One for the process, like the scan hub. There is one machine and one door.
pins = Throttle()
