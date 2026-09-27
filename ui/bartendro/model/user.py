# -*- coding: utf-8 -*-
from flask_login import UserMixin
from sqlalchemy import Boolean, Column, Float, Integer, UnicodeText
from werkzeug.security import check_password_hash, generate_password_hash

from bartendro import db

#: Runs the bar: recipes, ingredients, dispensers, options, network.
ROLE_ADMIN = 'admin'
#: Works the bar: pours, cleans, tests pumps, reads reports.
ROLE_STAFF = 'staff'
#: Drinks at the bar. No additional access -- being known is the whole point,
#: so the machine can log what this person poured and show them their own
#: evening rather than everybody's.
ROLE_GUEST = 'guest'

ROLES = (ROLE_ADMIN, ROLE_STAFF, ROLE_GUEST)


class User(UserMixin, db.Model):
    """Someone the machine can tell apart from someone else.

    One table for all three roles, because the difference between them is what
    they may do, not what they are. A guest is authenticated without being
    authorised: the machine knows who poured that drink and nothing follows
    from it but a better screen.

    A guest is normally identified by the glass in their hand, so
    `password_hash` is null for almost all of them -- a password prompt at a
    party is a thing nobody will do. Staff and admins end up with one, but not
    necessarily from the moment the account exists: see `awaiting_setup`, which
    is an account made ahead of the person it is for. The column could not
    enforce it either way, since it cannot tell why it is empty.

    The screens no longer offer a guest a password; they offer a PIN, which is
    short enough that somebody will actually set one and guards the narrow
    thing worth guarding (see `pin_hash`). The column stays because guests who
    set one before that still have it, and because it costs nothing to keep.
    """

    __tablename__ = 'user'
    id = Column(Integer, primary_key=True)
    #: What they are called, and what they type to log in. Unique so that two
    #: people cannot both be "Sam" and share an evening's drinking.
    name = Column(UnicodeText, nullable=False, unique=True)
    role = Column(UnicodeText, nullable=False, default=ROLE_GUEST, server_default='guest')
    #: Null means there is no password, not that the password is blank. Only a
    #: guest may be in that state.
    password_hash = Column(UnicodeText)
    #: A short secret, and what it means depends on who set it.
    #:
    #: For staff it is how a wristband becomes a login: the band is the
    #: username, not the password -- a tag's number is readable by any phone
    #: that gets near it, so on its own it identifies and proves nothing.
    #:
    #: For a guest it is a step-up rather than a login. Tapping still logs them
    #: straight in; the PIN is asked for only when they reach their own
    #: blood-alcohol figure or their own details, which is the only part a
    #: glass left on the bar could otherwise abuse. Almost nobody sets one, and
    #: nothing asks those who do not.
    #:
    #: Hashed like the password and kept apart from it: a full password typed
    #: on a tablet behind a bar is the thing the band exists to avoid, and
    #: reusing the password would make the two as strong as the weaker.
    pin_hash = Column(UnicodeText)
    #: Optional, and nothing reads it yet: nobody logs in with it and nothing
    #: is sent to it. Not unique, because a claim at the welcome screen must
    #: not fail for a reason somebody standing at a drinks machine cannot act
    #: on. "" means not given.
    email = Column(UnicodeText, nullable=False, default='', server_default='')
    #: Optional, like the address, and read by nobody: no message is sent to
    #: it. "" means not given.
    phone = Column(UnicodeText, nullable=False, default='', server_default='')
    #: A picture taken at the tablet when they first claimed a glass. Stored
    #: the way drink and ingredient pictures are: a URL under the uploads dir.
    photo = Column(UnicodeText, nullable=False, default='', server_default='')

    # --- what the blood-alcohol estimate needs ------------------------------
    #
    # Both optional, and both only ever feed that one number. Somebody who
    # gives neither is estimated against a default build rather than refused
    # an answer -- see bartendro/bac.py, which owns the assumption.

    #: Pounds. 0 means not given. Stored as entered rather than converted, so a
    #: number somebody typed reads back as the number they typed; the estimate
    #: converts once, where the arithmetic is.
    weight_lb = Column(Float, nullable=False, default=0, server_default='0')
    #: '', 'male' or 'female'. Asked because the two have different average
    #: body-water fractions, which is the whole of its use here.
    sex = Column(UnicodeText, nullable=False, default='', server_default='')
    #: Keep my name off the wall.
    #:
    #: The board in the room says who ordered what, which is a bartender saying
    #: it out loud and is most of the fun of having one. It is also a thing
    #: somebody can reasonably not want, and the only person who can judge that
    #: is them -- so it is theirs to set, on their own account, and it is off
    #: by default because a feed of anonymous drinks is not a feed.
    #:
    #: Only the public board. The reports behind a staff login still say who
    #: poured what: that is the machine's record of its own night, and a guest
    #: opting out of a wall display is not opting out of being served.
    hide_on_wall = Column(Boolean, nullable=False, default=False, server_default='0')
    created_at = Column(Integer, nullable=False, default=0, server_default='0')
    #: Last swipe or login, and 0 for somebody who has never turned up at all.
    #: What a "clear the guests from last night" action sorts on -- deleting
    #: someone mid-party because they nursed one drink for two hours is worse
    #: than a stale list.
    last_seen = Column(Integer, nullable=False, default=0, server_default='0')

    query = db.session.query_property()

    def __init__(self, name='', role=ROLE_GUEST, created_at=0):
        self.name = name
        self.role = role
        self.email = ''
        self.phone = ''
        self.photo = ''
        self.weight_lb = 0
        self.sex = ''
        self.hide_on_wall = False
        self.created_at = created_at
        # Not `created_at`. Being entered on the people page is not being seen,
        # and an account an administrator made this morning for somebody who
        # has not turned up yet read as "seen today" -- which is the one thing
        # that column exists to answer. Whoever actually turns up sets it:
        # logging in does, and so does tapping a glass.
        self.last_seen = 0

    # --- passwords ----------------------------------------------------------
    #
    # scrypt, by way of werkzeug, which Flask already brings in -- so there is
    # nothing extra to install and nothing to compile on the Pi. What was here
    # before was `password == app.options.login_passwd`: the password in plain
    # text in the options table, sent to the browser on every settings load.

    def set_password(self, raw):
        """Give this user a password. Blank removes it, which only a guest may
        be left in -- the caller decides that, since the column cannot."""
        self.password_hash = generate_password_hash(raw) if raw else None

    def check_password(self, raw):
        """Whether `raw` is this user's password.

        False when there is no password at all, rather than true: a guest
        without one is identified by the glass in their hand, and must not be
        loggable-into by anyone who guesses the empty string.
        """
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, raw)

    @property
    def has_password(self):
        return bool(self.password_hash)

    def set_pin(self, raw):
        """Give this user a PIN, or blank to take it away."""
        self.pin_hash = generate_password_hash(raw) if raw else None

    def check_pin(self, raw):
        """Whether `raw` is this user's PIN.

        False when there is none, for the same reason check_password is: a
        staff member who has not set one logs in the way they always did, and
        must not be reachable by tapping a band and guessing nothing.
        """
        if not self.pin_hash:
            return False
        return check_password_hash(self.pin_hash, raw)

    @property
    def has_pin(self):
        return bool(self.pin_hash)

    @property
    def awaiting_setup(self):
        """A staff or admin account nobody has finished making yet.

        An administrator adds somebody to the rota before they arrive, and does
        not want to invent a password for them and then read it out across a
        room. So the account can be made with neither secret, and the person it
        is for sets both the first time they log in.

        Neither secret, deliberately: with a password it is an ordinary
        account, and with a PIN alone it is reachable by wristband, which is
        somebody having already been handed one. It is only this state -- no
        way in at all -- that the claim below opens, and claiming closes it.

        Never true of a guest. A guest with no password is the ordinary case,
        not an unfinished account: they are known by the glass in their hand.
        """
        return self.is_staff and not self.has_password and not self.has_pin

    # --- roles ---------------------------------------------------------------

    @property
    def is_admin(self):
        return self.role == ROLE_ADMIN

    @property
    def is_staff(self):
        """Staff or better. An admin can do anything staff can."""
        return self.role in (ROLE_ADMIN, ROLE_STAFF)

    def __repr__(self):
        return "<User(%s,'%s',%s)>" % (self.id or -1, self.name, self.role)
