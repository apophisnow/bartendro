# -*- coding: utf-8 -*-
"""Which build of the browser app this machine is serving.

A deploy replaces the files and restarts the server, and every screen in the
building goes on running whatever it loaded into memory -- silently, with no
sign that it is now a version behind. That is not a theory: a fix shipped to
the bar, the machine served it, and the tablet went on sending the old request
for another quarter of an hour because nobody had reloaded the page.

The browser cannot notice on its own. It holds no version of itself, and the
one thing that does change per build -- the hashed name of the bundle -- is
inside a page it is not going to fetch again. So the machine says, on the
status poll every screen already makes, and a screen that sees a different
answer from the one it started with reloads itself.

What identifies a build is the app shell: `index.html` names the hashed bundle,
so its contents change when and only when the front end changes. Hashed rather
than read, because the name of the bundle is not the machine's business and a
short hash cannot be mistaken for something to display.

It is served by Caddy rather than by this app, which is why it is looked up by
path and why an empty answer has to be ordinary. In development there is no
build at all -- vite serves the app and replaces modules in place -- and on a
machine built some other way it may be anywhere. An empty id means "no opinion"
and the screens leave themselves alone.
"""

import hashlib
import logging
import os

log = logging.getLogger('bartendro')

#: Where a deployed app shell sits. `scripts/deploy.sh` rsyncs the built
#: frontend to <root>/www, and this module lives at <root>/ui/bartendro.
#:
#: Worked out from this file rather than from the working directory, which is
#: the server's and not ours: the same rule STATIC_IMAGE_ROOT follows, and for
#: the same reason -- a path that depends on where something was started from
#: is a path that is right until somebody starts it differently.
DEFAULT_SHELL = os.path.join(os.path.dirname(__file__), '..', '..', 'www',
                             'index.html')

#: Overridable for a machine laid out some other way, and for a test.
SHELL = os.environ.get('BARTENDRO_APP_SHELL', DEFAULT_SHELL)

#: The answer, and what it was worked out from, so a poll costs a stat rather
#: than a read and a hash. A deploy changes the mtime; nothing else here does.
_cached = {'stamp': None, 'id': ''}


def app_build():
    """A short id for the browser app being served, or '' if there is none.

    Empty is an ordinary answer and not a failure: it means this machine is
    not serving a built app -- a development server, or a layout this does not
    know about -- and a screen that gets it should do nothing.
    """
    try:
        stamp = os.stat(SHELL).st_mtime_ns
    except OSError:
        # No shell where one was expected. Said once at startup by whoever
        # cares; not worth a line in the log on every poll.
        _cached['stamp'], _cached['id'] = None, ''
        return ''

    if _cached['stamp'] == stamp:
        return _cached['id']

    try:
        with open(SHELL, 'rb') as fh:
            digest = hashlib.sha1(fh.read()).hexdigest()[:8]
    except OSError as err:
        log.warning("Could not read the app shell at %s: %s", SHELL, err)
        digest = ''

    _cached['stamp'], _cached['id'] = stamp, digest
    return digest
