# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Boolean, Column, ForeignKey, Integer, UnicodeText

#: Works the bar: the tablet people walk up to. Pours, claims glasses, and
#: holds the scan stream.
ROLE_CONTROL = 'control'
#: Shows the room how the night is going, and nothing else. No pour button, no
#: tags, and it lands on the dashboard rather than the menu.
ROLE_DISPLAY = 'display'

#: A phone staff carry to read tags with -- a crate of glasses, a box of
#: bands. It posts what it reads and does nothing else: no menu, no pouring,
#: and it is sent no scans, because it is where they come from.
ROLE_SCANNER = 'scanner'

DEVICE_ROLES = (ROLE_CONTROL, ROLE_DISPLAY, ROLE_SCANNER)


class Device(db.Model):
    """A browser the bar has decided is part of the bar.

    Every screen that can reach the machine looks alike to it: the tablet on
    the counter, the television in the corner and a phone in the car park all
    arrive as the same anonymous request. That is fine for reading the menu and
    wrong for everything else -- the tablet runs logged out all night, so
    "anonymous" is exactly what a pour and a tag stream have had to be open to.

    Pairing is how a screen stops being anonymous without being somebody. The
    token lives in a cookie; this row is what the token names, and deleting it
    is how a device is revoked. That is the whole reason the row exists rather
    than trusting a signed cookie on its own: a signature cannot be withdrawn.

    Nothing here replaces logging in. A staff password is the stronger
    credential and reaches what it always did from any browser at all; what a
    device says is only whether an *anonymous* screen is one of the bar's.
    """

    __tablename__ = 'device'
    id = Column(Integer, primary_key=True)
    #: What somebody would call it when deciding whether to revoke it: "bar
    #: tablet", "tv in the corner".
    name = Column(UnicodeText, nullable=False, default='', server_default='')
    #: One of DEVICE_ROLES. Chosen by the admin when they make the
    #: code, not by the device redeeming it -- the person standing at the bar
    #: knows which screen this is, and a screen that could name its own role
    #: could name the more powerful one.
    role = Column(UnicodeText, nullable=False, default=ROLE_CONTROL, server_default='control')
    #: SHA-256 of the cookie's token. A fast hash on purpose, unlike the
    #: password and PIN beside it: those are short and guessable so they are
    #: made expensive to try, while this is 32 random bytes that no amount of
    #: guessing reaches, and it is checked on every single request.
    #: Indexed rather than unique, as every machine has it; 32 random bytes do
    #: not collide.
    token_hash = Column(UnicodeText, nullable=False, index=True)
    #: Who paired it, kept so a list of screens can say who let each one in.
    #: Null if that account has since been deleted.
    paired_by = Column(Integer, ForeignKey('user.id'), nullable=True)
    created_at = Column(Integer, nullable=False, default=0, server_default='0')
    #: Last request this device made, so a list can show which screens are
    #: still in the building and which were unplugged months ago.
    last_seen = Column(Integer, nullable=False, default=0, server_default='0')

    query = db.session.query_property()

    def __init__(self, name='', role=ROLE_CONTROL, token_hash='',
                 paired_by=None, created_at=0):
        self.name = name
        self.role = role
        self.token_hash = token_hash
        self.paired_by = paired_by
        self.created_at = created_at
        self.last_seen = created_at

    @property
    def is_control(self):
        return self.role == ROLE_CONTROL

    @property
    def is_scanner(self):
        return self.role == ROLE_SCANNER

    def __repr__(self):
        return "<Device(%s,'%s',%s)>" % (self.id or -1, self.name, self.role)


class PairingCode(db.Model):
    """A short code an admin reads out and somebody types into a new screen.

    Short because it is typed on whatever the new screen is, which may be a
    television with a remote control. Short-lived and single-use to make up
    for being short: it is worth guessing for ten minutes and worth nothing
    afterwards, and pairing.py slows guessing down on top of that.

    Hashed the expensive way, unlike the device token above, and for the
    opposite reason: this one is short enough that the cost of trying matters.
    Rows are kept after use so that "paired at" is answerable and a code cannot
    be redeemed twice by deleting nothing.
    """

    __tablename__ = 'pairing_code'
    id = Column(Integer, primary_key=True)
    code_hash = Column(UnicodeText, nullable=False)
    #: What the device being paired will be called, and what it will be
    #: allowed to do. Both are settled here, when the admin makes the code.
    name = Column(UnicodeText, nullable=False, default='', server_default='')
    role = Column(UnicodeText, nullable=False, default=ROLE_CONTROL, server_default='control')
    made_by = Column(Integer, ForeignKey('user.id'), nullable=True)
    created_at = Column(Integer, nullable=False, default=0, server_default='0')
    #: Unix seconds. Past this it is not a code any more.
    expires_at = Column(Integer, nullable=False, default=0, server_default='0')
    #: Set when it is redeemed. A used code stays a used code.
    used_at = Column(Integer, nullable=False, default=0, server_default='0')
    used = Column(Boolean, nullable=False, default=False, server_default='0')

    query = db.session.query_property()

    def __init__(self, code_hash='', name='', role=ROLE_CONTROL,
                 made_by=None, created_at=0, expires_at=0):
        self.code_hash = code_hash
        self.name = name
        self.role = role
        self.made_by = made_by
        self.created_at = created_at
        self.expires_at = expires_at
        self.used_at = 0
        self.used = False

    def live_at(self, now):
        return not self.used and now < self.expires_at

    def __repr__(self):
        return "<PairingCode(%s,'%s',%s)>" % (self.id or -1, self.name,
                                              'used' if self.used else 'live')
