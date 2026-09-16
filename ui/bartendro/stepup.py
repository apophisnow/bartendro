# -*- coding: utf-8 -*-
"""Having proved a PIN, for as long as this browser is this person.

A guest's PIN is deliberately not a login. Tapping a glass or a band logs them
straight in and their drinks are attributed, exactly as before -- putting a
keypad between somebody and a drink would undo the whole point of a tag, and
almost nobody would set one.

What it guards is narrower: their own blood-alcohol estimate and their own
details. Those are the only part a glass left on the bar could actually abuse,
because everything else a found glass buys is a drink logged to the wrong name.

So it works the way `sudo` does. Give the PIN once and the session is marked;
the screens holding personal data check the mark rather than asking again on
every request.

The mark is kept against a user id rather than as a bare flag, so it cannot
outlive the person it was given for -- a browser that logs out and is claimed
by the next guest starts again.

A guest who never sets a PIN is never asked for one, and nothing here applies.
"""

from flask import session
from flask_login import current_user

#: Where the mark lives in the signed session cookie, alongside flask_login's
#: own keys. Signed with the machine's key, so a browser cannot award itself
#: one -- see bartendro/secrets_file.py.
KEY = 'pin_ok'


def remember(user):
    """This person has just given their PIN."""
    session[KEY] = user.id


def forget():
    """Drop the mark. Logging out and changing a PIN both should."""
    session.pop(KEY, None)


def verified(user=None):
    """Whether the mark is this person's.

    False for somebody with no PIN is the wrong answer, so callers ask
    `needed` instead: what they want to know is whether to stop, and there is
    nothing to prove when there is nothing set.
    """
    who = current_user if user is None else user
    if not getattr(who, 'is_authenticated', False):
        return False
    return session.get(KEY) == who.id


def needed(user=None):
    """Whether this person still has to prove a PIN before seeing their own.

    No PIN means no, which is the ordinary case and the reason a guest who
    never sets one sees no change anywhere.
    """
    who = current_user if user is None else user
    if not getattr(who, 'has_pin', False):
        return False
    return not verified(who)
