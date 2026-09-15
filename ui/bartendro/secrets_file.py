# -*- coding: utf-8 -*-
"""The key this machine signs its session cookies with.

It used to be a constant in the source, which meant every Bartendro ever built
shared it -- and since the session cookie is what says who you are, anyone with
a copy of the repo could sign one that any machine would accept. The password
was never the gate; it only guarded the form.

So each machine makes its own on first boot and keeps it in the instance
directory, which deploy.sh excludes from the rsync and git ignores. It lives
outside the database on purpose: restoring a backup taken from another machine
should not import that machine's sessions.
"""

import logging
import os
import secrets
import stat

log = logging.getLogger('bartendro')

FILENAME = 'secret_key'


def load_or_create(instance_path):
    """This machine's signing key, making one the first time it is asked.

    Readable only by the user running the server: a key anyone on the box can
    read is a key anyone on the box can forge a session with.
    """

    path = os.path.join(instance_path, FILENAME)

    try:
        with open(path) as handle:
            key = handle.read().strip()
        if key:
            return key
        log.warning("%s is empty; making a new key", path)
    except IOError:
        pass

    key = secrets.token_hex(32)
    try:
        os.makedirs(instance_path, exist_ok=True)
        # Opened with the mode set rather than chmod'ed afterwards, so the key
        # is never on disk world-readable, even briefly.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                     stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, 'w') as handle:
            handle.write(key)
        log.info("Wrote a new session key to %s", path)
    except OSError as err:
        # A read-only filesystem, or a directory owned by someone else. The
        # machine still runs; its sessions just do not survive a restart, which
        # is a far better failure than refusing to pour.
        log.warning("Cannot write %s (%s); this boot's sessions will not "
                    "outlive the process", path, err)

    return key
