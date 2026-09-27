# -*- coding: utf-8 -*-
"""Claiming a machine that nobody owns yet.

A fresh install has an administrator with no password. That account cannot be
logged into -- `check_password` refuses a null hash outright rather than
comparing against it -- so the machine is not open; it is unclaimed. Setup is
how it stops being either.

The alternative was shipping a password, which is what this replaces. A
constant in the repository is a password on every machine ever built, and
the first migration takes it away from the ones that already have it -- see
`_seed_the_first_admin` in alembic/versions/0001.

**Pending is derived, never stored.** "No administrator has a password" is a
question the database can always answer, so there is no flag to set, forget to
clear, or restore from a backup in the wrong state. Setting one makes the
answer no, which is what closes these endpoints -- they check on every request
rather than being mounted conditionally, because Flask registers routes once at
import and the state changes while the process runs.

**The first browser claims it.** Two people opening the machine on its own
access point at the same moment is a race with an administrator at the end of
it, so the first to ask gets a cookie and the others are told to wait. The
claim lapses, because the alternative is a machine bricked by a closed tab.
"""

import secrets
from time import time

from flask import after_this_request, request
from flask_login import login_user
from spectree import Response as Spec
from werkzeug.exceptions import Conflict, Forbidden

from bartendro import app, db, samesite
from bartendro.model.user import User, ROLE_ADMIN
from bartendro.schema import FirstAdmin, SetupClaimed, Session
from bartendro.spec import api
from bartendro.view.ws.misc import session_for

#: The cookie naming the browser that is doing the setting up. Signed with the
#: machine's own key, like the session cookie beside it.
CLAIM_COOKIE = 'bartendro_setup'

#: How long a claim stands. Long enough to find a password somebody is happy
#: with, short enough that a browser closed mid-setup is a wait rather than a
#: re-provision -- and it protects nothing once setup is done, because these
#: endpoints stop answering at all.
CLAIM_SECONDS = 30 * 60

#: Set when a claim is made, read when one is checked. In memory rather than on
#: a row: it describes the next half hour, not the machine, and a restart
#: giving up the claim is the recovery path rather than a bug.
_claim = {}


def setup_pending():
    """Whether this machine still has nobody who can administer it.

    Asked of the database every time. A machine restored from a backup taken
    before setup is pending again, correctly, with nothing to reconcile.
    """
    return not (db.session.query(User)
                .filter(User.role == ROLE_ADMIN,
                        User.password_hash.isnot(None))
                .first())


def claimed_by_somebody_else():
    """Whether another browser is part-way through setting this machine up."""
    token = _claim.get('token')
    if not token or int(time()) - _claim.get('at', 0) > CLAIM_SECONDS:
        return False
    return request.cookies.get(CLAIM_COOKIE) != token


def _refuse_unless_pending():
    if not setup_pending():
        # Not 404: the caller asked a reasonable question and the answer is
        # that this machine already has an administrator, which is worth
        # saying rather than pretending the address never existed.
        raise Forbidden("This machine has already been set up")


@app.route('/ws/setup/claim', methods=['POST'])
@api.validate(resp=Spec(HTTP_200=SetupClaimed))
def ws_setup_claim():
    """Take the machine, if nobody else is already taking it."""
    _refuse_unless_pending()

    if claimed_by_somebody_else():
        raise Conflict("Somebody else is setting this machine up")

    token = secrets.token_urlsafe(32)
    _claim['token'] = token
    _claim['at'] = int(time())

    # Set on the way out rather than by building the response here, so the
    # body still goes through the model spectree validates against.
    @after_this_request
    def remember(answer):
        answer.set_cookie(CLAIM_COOKIE, token, max_age=CLAIM_SECONDS,
                          httponly=True, samesite=samesite.samesite())
        return answer

    return SetupClaimed(claimed=True)


@app.route('/ws/setup', methods=['POST'])
@api.validate(json=FirstAdmin, resp=Spec(HTTP_200=Session))
def ws_setup():
    """Name the administrator and give them a password, then log them in.

    The seeded row is renamed rather than replaced, so anything already
    pointing at it -- a pour, an option, a tag -- keeps pointing at it.
    """
    _refuse_unless_pending()

    if claimed_by_somebody_else():
        raise Conflict("Somebody else is setting this machine up")

    body = request.context.json
    name = (body.name or '').strip()
    if not name:
        raise Conflict("The administrator needs a name")
    if not body.password:
        raise Conflict("The administrator needs a password")

    admin = (db.session.query(User)
             .filter(User.role == ROLE_ADMIN)
             .order_by(User.id).first())
    if admin is None:
        # A database with no administrator at all, which 0009 should have
        # prevented. Make one rather than refusing: the machine is unusable
        # either way, and this way it stops being.
        admin = User(name, ROLE_ADMIN, int(time()))
        db.session.add(admin)

    clash = (db.session.query(User)
             .filter(db.func.lower(User.name) == name.lower(),
                     User.id != admin.id).first())
    if clash:
        raise Conflict("Somebody here is already called %s" % name)

    admin.name = name
    admin.set_password(body.password)
    admin.last_seen = int(time())
    login_user(admin)
    db.session.commit()

    _claim.clear()
    return session_for()
