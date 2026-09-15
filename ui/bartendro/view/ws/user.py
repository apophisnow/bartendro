# -*- coding: utf-8 -*-
"""The people the machine knows, and who may change that list.

Administrators only. Not because a staff login is untrusted, but because the
list is how access itself is granted -- anyone who can edit it can promote
themselves, so editing it and being an admin are the same privilege.

What this replaces: one username and one password, stored in the options table
in plain text, shared by everybody who worked the bar, and changed only by
telling everyone the new one.
"""

from time import time
from typing import List

from flask import request
from flask_login import current_user
from spectree import Response as Spec
from werkzeug.exceptions import BadRequest, Conflict, NotFound

from bartendro import app, db
from bartendro.auth import admin_required
from bartendro.model.user import User, ROLE_ADMIN, ROLE_GUEST
from bartendro.schema import Ok, UserAccount, UserDraft
from bartendro.spec import api


def _out(user):
    return UserAccount(
        id=user.id,
        name=user.name or '',
        role=user.role or ROLE_GUEST,
        # Whether one is set. The hash itself never leaves the machine.
        has_password=user.has_password,
        photo=user.photo or '',
        created_at=user.created_at or 0,
        last_seen=user.last_seen or 0,
    )


def _named(name, besides=None):
    """The user already called that, if there is one.

    Case-insensitive: two people who are each "Sam" would share an evening's
    drinking and confuse whoever is reading the log afterwards.
    """
    query = (db.session.query(User)
             .filter(db.func.lower(User.name) == name.strip().lower()))
    if besides is not None:
        query = query.filter(User.id != besides)
    return query.first()


def _admins_left(besides):
    return (db.session.query(User)
            .filter(User.role == ROLE_ADMIN, User.id != besides).count())


@app.route('/ws/users')
@admin_required
@api.validate(resp=Spec(HTTP_200=List[UserAccount]))
def ws_users_list():
    """Everyone, newest guests last."""
    users = db.session.query(User).order_by(User.role, db.func.lower(User.name)).all()
    return [_out(u) for u in users]


@app.route('/ws/users', methods=['POST'])
@admin_required
@api.validate(json=UserDraft, resp=Spec(HTTP_200=UserAccount))
def ws_user_create():
    draft = request.context.json

    name = draft.name.strip()
    if not name:
        raise BadRequest("A person needs a name")
    if _named(name):
        raise Conflict("Somebody is already called %s" % name)
    # A staff or admin account with no password cannot be logged into at all,
    # so making one is a mistake worth catching rather than a state to allow.
    if draft.role != ROLE_GUEST and not draft.password:
        raise BadRequest("%s needs a password to log in with" % name)

    now = int(time())
    user = User(name, draft.role, now)
    user.photo = draft.photo
    user.set_password(draft.password)
    db.session.add(user)
    db.session.commit()
    return _out(user)


@app.route('/ws/users/<int:user_id>', methods=['POST'])
@admin_required
@api.validate(json=UserDraft, resp=Spec(HTTP_200=UserAccount))
def ws_user_save(user_id):
    """Change one person. Anything not sent is left alone."""
    user = db.session.get(User, user_id)
    if user is None:
        raise NotFound("No such person: %d" % user_id)

    draft = request.context.json
    sent = draft.model_fields_set

    if 'name' in sent:
        name = draft.name.strip()
        if not name:
            raise BadRequest("A person needs a name")
        if _named(name, besides=user.id):
            raise Conflict("Somebody is already called %s" % name)
        user.name = name

    if 'role' in sent and draft.role != user.role:
        # The last administrator cannot demote themselves out of existence:
        # there would be nobody left who could put one back.
        if user.role == ROLE_ADMIN and not _admins_left(besides=user.id):
            raise BadRequest("%s is the only administrator" % user.name)
        user.role = draft.role

    if 'photo' in sent:
        user.photo = draft.photo

    if draft.clear_password:
        if user.role != ROLE_GUEST:
            raise BadRequest("%s would have no way to log in" % user.name)
        user.set_password(None)
    elif draft.password:
        user.set_password(draft.password)

    db.session.commit()
    return _out(user)


@app.route('/ws/users/<int:user_id>', methods=['DELETE'])
@admin_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_user_delete(user_id):
    """Remove someone.

    Their pours stay in the history with a user_id pointing nowhere, which is
    the honest record: the drinks were poured, and who for is no longer known.
    """
    user = db.session.get(User, user_id)
    if user is None:
        raise NotFound("No such person: %d" % user_id)

    # Both guards exist so that the machine cannot be left with nobody who can
    # administer it -- which, on a box whose whole point is running unattended
    # at a party, means reaching for the SD card.
    if getattr(current_user, 'id', None) == user.id:
        raise BadRequest("You cannot remove your own account")
    if user.role == ROLE_ADMIN and not _admins_left(besides=user.id):
        raise BadRequest("%s is the only administrator" % user.name)

    db.session.delete(user)
    db.session.commit()
    return Ok()
