# -*- coding: utf-8 -*-
"""What every cookie this machine sets says about SameSite, decided in one place.

Lax, except to WebKit on iOS 12 -- every browser on an iPad or iPhone that
cannot go past iOS 12, which is Safari and Chrome alike, since Chrome on iOS
is WebKit underneath. That WebKit keeps a Lax cookie and sends it when the
address bar loads a page, and withholds it from the page's own fetch and XHR,
same site or not, whatever `credentials` they ask for.

Found on the iPad on the bar. Typing /ws/session into its address bar showed
it as the paired control screen; the menu's fetch of the same URL a second
later arrived with no cookie, as did XHR and fetch with credentials "include".
So the machine saw an anonymous browser, the menu decided the reader was not
beside it, and a tapped glass did nothing. The login cookie is Lax too, so a
guest logged in by tapping would have been logged out again by the very next
request.

Leaving the attribute off is what browsers did before SameSite existed, and is
the fix Chromium's own guidance gives for iOS 12's other SameSite bug. What it
gives up, for those devices only, is Lax's refusal to send the cookie on a
request another site made -- see SESSION_COOKIE_SAMESITE in __init__ for what
that protects. The alternative was to give up Lax for every browser, to fix a
device that is the exception.
"""
import re

from flask import has_request_context, request

LAX = 'Lax'

#: "(iPad; CPU OS 12_5_8 like Mac OS X)", "(iPhone; CPU iPhone OS 12_4 ...)".
#: Keyed on the OS rather than the browser because on iOS the browser is not
#: the one deciding: every one of them is the system's WebKit.
_IOS_12 = re.compile(r'\((?:iPhone|iPad|iPod)[^)]*\bOS 12_')


def withholds_lax(user_agent):
    """Whether this browser would keep a Lax cookie from its own requests."""
    return bool(_IOS_12.search(user_agent or ''))


def samesite():
    """The SameSite value for a cookie set on this request: 'Lax', or None."""
    if has_request_context() and withholds_lax(request.headers.get('User-Agent')):
        return None
    return LAX
