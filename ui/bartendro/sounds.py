# -*- coding: utf-8 -*-
"""Sounds the machine makes, and the ones a bar brings of its own.

A few clips ship with the frontend and are served out of `www/sounds`. Anything
a bar uploads lands here instead, under `content/static/sounds`, next to the
pictures and for the same reasons: it belongs to the machine rather than to the
build, it survives a deploy, and it is backed up with everything else the bar
has put in by hand.

Which clip goes with which moment is an option apiece, so assigning one is the
same kind of change as any other setting and needs no new table.

Nothing is re-encoded. A picture is shrunk on the way in because the machine
serves it over its own access point to a tablet that will draw it 200px wide;
a sound has no equivalent -- there is no "too detailed" to throw away, and
re-encoding a clip is how it comes out worse than it went in. The only defence
is a size ceiling.
"""

import logging
import os
import re

from werkzeug.exceptions import BadRequest

log = logging.getLogger('bartendro')

#: What a browser will actually play. Deliberately short: mp3 is the one every
#: browser agrees on, and the rest are here because somebody will already have
#: the file in that format and converting it by hand is a chore.
ALLOWED_EXTENSIONS = {'mp3', 'wav', 'ogg', 'm4a', 'aac', 'webm'}

#: Big enough for any doorbell, chime or eight-second joke, small enough that a
#: mistaken upload of somebody's album cannot fill the SD card. The machine has
#: to serve this over its own access point at a party.
MAX_BYTES = 5 * 1024 * 1024

STATIC_SOUND_ROOT = os.path.join(os.path.dirname(__file__), '..', 'content',
                                 'static', 'sounds')

#: Served from here, which is Flask's static mount rather than the frontend
#: build. A clip a bar uploaded outlives the build; a shipped one does not.
URL_PREFIX = '/static/sounds/'

#: What a name may contain once it has been cleaned up. Anything else is
#: replaced, so a file called "Karl's mix (final)(2).mp3" becomes something
#: that can be put in a URL without quoting it.
_UNSAFE = re.compile(r'[^A-Za-z0-9._-]+')


#: Clips that ship with the frontend build, served out of `www/sounds`. Listed
#: here so the picker has one source of truth: the machine cannot read the
#: build's folder, and somebody choosing a sound has no reason to care which
#: half of the machine a file arrived from.
SHIPPED = (
    '/sounds/chime.mp3',
    '/sounds/cutoff.mp3',
    '/sounds/ding.mp3',
    '/sounds/hellothere.mp3',
    '/sounds/jumpscare.mp3',
    '/sounds/shots.mp3',
    '/sounds/surprise-snake.mp3',
    '/sounds/wow.mp3',
)


def _allowed(filename):
    return ('.' in filename
            and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS)


def clean_name(filename):
    """A filename safe to serve, keeping enough of the original to recognise.

    The name is what an operator picks from a list weeks later, so "bell.mp3"
    survives as "bell.mp3" rather than becoming a hash nobody can place.
    """
    name = os.path.basename(filename or '')
    stem, _, ext = name.rpartition('.')
    stem = _UNSAFE.sub('-', stem).strip('-.') or 'sound'
    return '%s.%s' % (stem[:60], ext.lower())


def _unique(directory, name):
    """`bell.mp3`, then `bell-2.mp3`. Uploading twice keeps both.

    Replacing silently would change a sound already assigned to an event,
    which is a surprising thing for "upload" to do to somebody else's setting.
    """
    if not os.path.exists(os.path.join(directory, name)):
        return name
    stem, _, ext = name.rpartition('.')
    for n in range(2, 1000):
        candidate = '%s-%d.%s' % (stem, n, ext)
        if not os.path.exists(os.path.join(directory, candidate)):
            return candidate
    raise BadRequest("Too many sounds by that name")


def save_upload(file_storage):
    """Save one uploaded clip and return the URL it is served from."""
    if file_storage is None or not file_storage.filename:
        raise BadRequest("No file provided")
    if not _allowed(file_storage.filename):
        raise BadRequest("Invalid file type. Allowed: %s"
                         % ", ".join(sorted(ALLOWED_EXTENSIONS)))

    # Measured by seeking rather than trusting a header: Content-Length is
    # whatever the client said it was.
    file_storage.stream.seek(0, os.SEEK_END)
    size = file_storage.stream.tell()
    file_storage.stream.seek(0)
    if size > MAX_BYTES:
        raise BadRequest("That file is %d MB; the limit is %d MB."
                         % (size // (1024 * 1024), MAX_BYTES // (1024 * 1024)))
    if size <= 0:
        raise BadRequest("That file is empty")

    if not os.path.exists(STATIC_SOUND_ROOT):
        os.makedirs(STATIC_SOUND_ROOT)

    name = _unique(STATIC_SOUND_ROOT, clean_name(file_storage.filename))
    file_storage.save(os.path.join(STATIC_SOUND_ROOT, name))
    return URL_PREFIX + name


def uploaded():
    """Every clip this bar has added, by URL, oldest name first."""
    try:
        names = os.listdir(STATIC_SOUND_ROOT)
    except OSError:
        return []
    return sorted(URL_PREFIX + n for n in names if _allowed(n))


def catalogue():
    """Everything assignable, shipped first, as (url, name, uploaded) triples.

    Shipped clips come back with every deploy, so they are not deletable and
    say so. An uploaded one is the bar's own and can be thrown away.
    """
    rows = [(url, os.path.basename(url), False) for url in SHIPPED]
    rows += [(url, os.path.basename(url), True) for url in uploaded()]
    return rows


def remove_upload(url):
    """Delete one uploaded clip. Quiet about one that is already gone.

    Only ever reaches inside the sounds folder: the name is taken apart and
    rebuilt rather than trusted, so a URL with a path in it cannot walk out.
    """
    if not url or not url.startswith(URL_PREFIX):
        return False
    name = os.path.basename(url[len(URL_PREFIX):])
    if not name or not _allowed(name):
        return False
    try:
        os.remove(os.path.join(STATIC_SOUND_ROOT, name))
        return True
    except OSError:
        return False
