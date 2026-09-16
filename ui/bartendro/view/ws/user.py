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
from werkzeug.exceptions import (BadRequest, Conflict, Forbidden, NotFound,
                                 Unauthorized)

from bartendro import app, db, images, stepup
from bartendro.auth import admin_required
from bartendro.model.user import User, ROLE_ADMIN, ROLE_GUEST
from bartendro.schema import (ImageSaved, Ok, ProfileUpdate, UserAccount,
                              UserDraft)
from bartendro.spec import api


def _out(user):
    return UserAccount(
        id=user.id,
        name=user.name or '',
        role=user.role or ROLE_GUEST,
        # Whether one is set. The hash itself never leaves the machine.
        has_password=user.has_password, has_pin=user.has_pin,
        email=user.email or '',
        phone=user.phone or '',
        weight_lb=user.weight_lb or 0,
        sex=user.sex if user.sex in ('male', 'female') else '',
        photo=user.photo or '',
        created_at=user.created_at or 0,
        last_seen=user.last_seen or 0,
    )


#: What somebody is asked and nobody is required to give. Each is written
#: only when it was actually sent, so a screen that edits one of them cannot
#: clear the rest -- the welcome form, the profile page and the people page
#: each send a different subset.
DETAILS = ('email', 'phone', 'weight_lb', 'sex')


def _apply_details(user, draft, sent=None):
    """Copy the optional fields off a draft onto a person.

    Shared by the three places that write them, because they had drifted
    apart once already: an administrator editing somebody could set an
    address the guest themselves could not.

    `sent` absent means write them all, which is what creating somebody does.
    """

    for field in DETAILS:
        if sent is not None and field not in sent:
            continue
        value = getattr(draft, field)
        if field == 'weight_lb':
            # Negative is not a rounder way of saying "rather not say"; 0 is,
            # and it is what the estimate reads as "they did not tell us".
            user.weight_lb = max(0.0, float(value or 0))
        elif field == 'sex':
            user.sex = value if value in ('male', 'female') else ''
        else:
            setattr(user, field, (value or '').strip())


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
    _apply_details(user, draft)
    user.set_password(draft.password)
    user.set_pin(draft.pin)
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

    _apply_details(user, draft, sent)

    if 'photo' in sent:
        user.photo = draft.photo

    if draft.clear_password:
        if user.role != ROLE_GUEST:
            raise BadRequest("%s would have no way to log in" % user.name)
        user.set_password(None)
    elif draft.password:
        user.set_password(draft.password)

    # No equivalent refusal for the PIN: nobody's only way in, since staff log
    # in with a password and a guest with the glass in their hand. Taking one
    # away puts a staff wristband beyond use, which is what revoking it means.
    if draft.clear_pin:
        user.set_pin(None)
    elif draft.pin:
        user.set_pin(draft.pin)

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


# --- your own account -------------------------------------------------------
#
# Everything above is an administrator editing somebody else. This is somebody
# editing themselves, which is a different privilege and so a different
# address: /ws/users/<id> would have to decide, per request, whether the caller
# is allowed to be talking about that id, and "me" cannot be got wrong.
#
# A guest gets here at all because tapping a glass logs them in. That is the
# point of the feature -- somebody who has been served a drink can put a face
# and a password on the name, so next week they are the same person rather than
# a new one.


@app.route('/ws/users/me')
@api.validate(resp=Spec(HTTP_200=UserAccount))
def ws_me():
    """The account this browser is logged in as."""
    if not current_user.is_authenticated:
        raise Unauthorized("Nobody is logged in")
    return _out(current_user)


@app.route('/ws/users/me', methods=['POST'])
@api.validate(json=ProfileUpdate, resp=Spec(HTTP_200=UserAccount))
def ws_me_save():
    """Change your own account: an address, a password.

    Not your name and not your role. The name is what every pour of yours is
    filed under and what staff log in with, and the role is the whole of the
    authorisation model -- letting an account holder set either on their own
    behalf turns a guest into whatever they fancy. Both stay an administrator's
    job on the people page.
    """
    if not current_user.is_authenticated:
        raise Unauthorized("Nobody is logged in")
    # A found glass logs somebody in as its owner. Changing who that owner is
    # is the one thing that should not follow from picking it up, so a PIN --
    # for the few who set one -- is asked for here and nowhere in the way of a
    # drink. See stepup.py.
    if stepup.needed():
        raise Forbidden("Your PIN first")

    body = request.context.json
    sent = body.model_fields_set

    _apply_details(current_user, body, sent)

    if body.password:
        # Whoever is holding the glass is already logged in as its owner, so
        # without this, picking somebody's tumbler up off the bar would let you
        # change the password that exists precisely so they can get their
        # identity back without the glass.
        #
        # Nothing to prove when there is no password yet: that is the ordinary
        # case -- a guest who tapped a glass and is now setting one for the
        # first time -- and there is no secret to ask them for.
        if current_user.has_password and not current_user.check_password(
                body.current_password):
            raise Forbidden("That is not your current password")
        current_user.set_password(body.password)

    if body.pin:
        # Same argument as the password above, and the same exemption: nothing
        # to prove when there is none yet, which is how somebody sets a first
        # one. Changing one they have needs the old one, because whoever picked
        # their glass up off the bar is already logged in as them.
        if current_user.has_pin and not current_user.check_pin(body.current_pin):
            raise Forbidden("That is not your current PIN")
        current_user.set_pin(body.pin)
        # They have just proved it, or just set it. Either way this browser
        # does not have to ask again.
        stepup.remember(current_user)
    elif body.clear_pin:
        if current_user.has_pin and not current_user.check_pin(body.current_pin):
            raise Forbidden("That is not your current PIN")
        current_user.set_pin(None)
        stepup.forget()

    db.session.commit()
    return _out(current_user)


@app.route('/ws/users/me/photo', methods=['POST'])
@api.validate(resp=Spec(HTTP_200=ImageSaved))
def ws_me_photo():
    """Your own picture, taken at the tablet or picked on a phone.

    Only ever your own. An address of the form /ws/users/<id>/photo would let
    anybody replace anybody's, and a tablet on a bar is not a device with one
    owner.

    Posted after the claim rather than with it, because the claim is what
    creates the guest and a picture needs a row to belong to.
    """
    if not current_user.is_authenticated:
        raise Unauthorized("Swipe a glass first")

    url = images.save_upload('guests', current_user.id, 'light',
                             request.files.get('file'))
    # The old one goes: people re-take a photo because they did not like the
    # first, and keeping it leaves a face nobody chose on the disk.
    if current_user.photo and current_user.photo != url:
        images.remove_upload(current_user.photo)
    current_user.photo = url
    db.session.commit()
    return ImageSaved(url=url)
