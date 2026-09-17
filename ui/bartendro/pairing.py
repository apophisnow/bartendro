# -*- coding: utf-8 -*-
"""Deciding whether a browser is one of the bar's screens.

The machine cannot tell its own tablet from a phone in the car park: both
arrive as an anonymous request over the same wifi. That was survivable while
anonymous meant "may read the menu", and stopped being once it also meant "may
pour" and "may hold the stream of every tag the reader sees".

A paired device is a browser carrying a token this machine issued. It is not a
login and does not become one -- it says which screen this is, not who is
standing at it.

**Off by default.** `devices_must_be_paired` starts false, so a machine that
upgrades into this behaves exactly as it did. Turning it on is the opt-in.

**It only ever gates anonymous requests.** A staff password is the stronger
credential: staff and admins reach what they always could from any browser,
which keeps recovery possible on a machine with no keyboard and keeps a staff
phone working as a tag reader without pairing it first. What pairing closes is
the anonymous case, which is the whole of the problem.
"""

import hashlib
import secrets
import threading
from time import time

from flask import request
from werkzeug.security import check_password_hash, generate_password_hash

from bartendro import app, db
from bartendro.model.device import (Device, PairingCode, DEVICE_ROLES,
                                    ROLE_CONTROL, ROLE_DISPLAY)

#: The cookie naming this screen. Long-lived: a tablet paired at the start of a
#: season should still be paired at the end of it.
COOKIE = 'bartendro_device'
COOKIE_YEARS = 5 * 365 * 24 * 3600

#: How long a pairing code is worth typing. Long enough to walk a code across
#: the room to a television, short enough that one read out and forgotten is
#: not a way in tomorrow.
CODE_SECONDS = 10 * 60

#: Crockford's base32: no I, L, O or U. The first three because they are the
#: characters people misread as 1, 1 and 0 when copying a code off one screen
#: onto another, and U because leaving it out keeps the alphabet from spelling
#: things at the bar's expense.
ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'
CODE_LENGTH = 6


def new_code():
    """A code to read out, and the hash to keep.

    Returned rather than stored in the clear, and shown to the admin exactly
    once: the point of hashing it is that a database taken off the machine does
    not carry live codes.
    """
    plain = ''.join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    return plain, generate_password_hash(plain)


def tidy(code):
    """What somebody typed, as the alphabet spells it.

    Dashes come from the way it is shown (`ABC-DEF`), and the rest is somebody
    typing lowercase on a phone keyboard.
    """
    return ''.join(ch for ch in (code or '').upper()
                   if ch in ALPHABET)


def _fingerprint(token):
    """SHA-256, because the thing being hashed is 32 random bytes.

    Deliberately not the scrypt used on passwords, PINs and pairing codes.
    Those are short enough to guess, so trying is made expensive; this is not,
    and it is checked on every request -- an expensive hash here would put
    scrypt in the path of every page load to buy nothing.
    """
    return hashlib.sha256((token or '').encode()).hexdigest()


def enforced():
    """Whether the bar is asking screens to be paired at all.

    Tolerates options not being loaded, the way the tag settings do: a startup
    failure should show as the startup error it is, rather than as a machine
    that has quietly started refusing to pour.
    """
    return bool(getattr(getattr(app, 'options', None),
                        'devices_must_be_paired', False))


def any_control():
    """Whether the bar has paired a screen as a control.

    Which is how the machine knows that one of its screens is *the* screen --
    the one standing next to the reader. Until somebody pairs one, nothing has
    said, and every screen has to be treated as though it might be that one.

    Nothing to do with `enforced` above: a bar can pair the tablet at the bar
    and never turn the switch on, and the answer here is still yes.
    """
    return (db.session.query(Device.id)
            .filter(Device.role == ROLE_CONTROL).first()) is not None


def this_device():
    """The device this request came from, or None if it carries no token.

    Stamps `last_seen` so a list of screens can say which are still in the
    building. Written at most once a minute: this runs on every request, and a
    tablet polling the status endpoint would otherwise be a write per poll.
    """
    token = request.cookies.get(COOKIE)
    if not token:
        return None

    device = (db.session.query(Device)
              .filter(Device.token_hash == _fingerprint(token)).first())
    if device is None:
        # A cookie naming a device that has been revoked. Nothing to do about
        # it here; the browser will be told to drop it when it next asks who
        # it is.
        return None

    now = int(time())
    if now - (device.last_seen or 0) > 60:
        device.last_seen = now
        db.session.commit()
    return device


def redeem(code, now=None):
    """Turn a typed code into a device, or raise ValueError saying why not.

    The token is returned rather than stored: this is the only moment it
    exists in the clear, and the cookie is where it goes.
    """
    now = int(time()) if now is None else now
    typed = tidy(code)
    if not typed:
        raise ValueError("Type the code shown on the machine")

    # Every live code is checked rather than looked up, because scrypt salts
    # each hash and there is nothing to look one up by. There are only ever a
    # handful outstanding -- an admin makes one when a screen is in front of
    # them -- so this is a short list, not a table scan that matters.
    live = (db.session.query(PairingCode)
            .filter(PairingCode.used == False,  # noqa: E712
                    PairingCode.expires_at > now).all())

    for row in live:
        if check_password_hash(row.code_hash, typed):
            break
    else:
        raise ValueError("That code does not work")

    token = secrets.token_urlsafe(32)
    device = Device(name=row.name, role=row.role,
                    token_hash=_fingerprint(token),
                    paired_by=row.made_by, created_at=now)
    db.session.add(device)

    # Single use. A code read out across a room has been overheard by everyone
    # in it, and the screen it was meant for has now used it.
    row.used = True
    row.used_at = now
    db.session.commit()
    return device, token


def remember(answer, token):
    """Put a freshly minted token on the response that announces it."""
    answer.set_cookie(COOKIE, token, max_age=COOKIE_YEARS,
                      httponly=True, samesite='Lax')
    return answer


def forget(answer):
    """Drop a cookie naming a device that no longer exists."""
    answer.delete_cookie(COOKIE)
    return answer


# --- slowing down guessing ---------------------------------------------------

#: Wrong codes before pairing shuts for a while, and how long that is. Shorter
#: than the PIN's ceiling because the thing being protected expires anyway:
#: a code is worth guessing for ten minutes and worthless after.
ALLOWED = 5
FIRST_WAIT = 20
MAX_WAIT = 120


def wait_after(failures):
    """How long to refuse, having been given this many wrong codes."""
    if failures <= ALLOWED:
        return 0
    return min(FIRST_WAIT * (2 ** (failures - ALLOWED - 1)), MAX_WAIT)


class Throttle(object):
    """One counter for the whole machine, rather than one per caller.

    pinlock.Throttle keys by user because a PIN belongs to somebody. A pairing
    code belongs to nobody yet -- that is what redeeming it decides -- so there
    is no account to count against, and the obvious substitute does not work
    either: Caddy sits in front of Flask, so every request arrives from
    127.0.0.1 and per-address counting would be this with extra steps.

    The cost is that somebody can stop pairing from working by guessing at it.
    That is worth taking: pairing is a thing an admin does once with a screen
    in front of them, waiting two minutes is an annoyance rather than an
    outage, and the alternative is a bucket that never fills.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._failures = 0
        self._until = 0

    def blocked_for(self, now):
        with self._lock:
            return max(0, int(self._until - now))

    def failed(self, now):
        with self._lock:
            self._failures += 1
            wait = wait_after(self._failures)
            if wait:
                self._until = now + wait
            return wait

    def passed(self):
        with self._lock:
            self._failures = 0
            self._until = 0


#: One for the process, like the scan hub and the PIN throttle beside it.
codes = Throttle()
