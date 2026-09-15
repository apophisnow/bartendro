# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Boolean, Column, ForeignKey, Integer, UnicodeText


class Glass(db.Model):
    """A physical glass with an NFC tag in its base.

    Durable inventory, not a person: a glass outlives whoever is drinking from
    it, goes through the dishwasher, and comes back to the next party. Who is
    holding it is temporary, which is what `claimed_at` is for -- a claim
    nobody released goes stale on its own, so glass 7 does not still belong to
    last week's Karl.

    Rows are preloaded from the tags themselves, so a swipe of an unknown tag
    is a glass nobody has entered yet rather than an error.
    """

    __tablename__ = 'glass'
    id = Column(Integer, primary_key=True)
    #: As the reader reports it, uppercase hex without separators. Unique: one
    #: tag is one glass, and scanning the same tag twice must find the same row.
    nfc_uid = Column(UnicodeText, nullable=False, unique=True)
    #: What is printed on it, if anything -- "7", "the tall one". For staff.
    label = Column(UnicodeText, nullable=False, default='')
    #: Filled to the brim, in ml. What a pour can be measured against, so the
    #: machine can refuse to put 300 ml into a 250 ml glass.
    capacity_ml = Column(Integer, nullable=False, default=0)
    #: Broken, lost, or otherwise out of circulation. Kept rather than deleted,
    #: so the pours attributed to it stay attributed.
    retired = Column(Boolean, nullable=False, default=False)
    created_at = Column(Integer, nullable=False, default=0)

    #: Who is drinking out of it. Null when nobody is.
    user_id = Column(Integer, ForeignKey('user.id'), nullable=True)
    #: When they picked it up. See CLAIM_SECONDS in view/ws/glass.py: a claim
    #: older than that is treated as nobody's, because a party ends and nobody
    #: goes round releasing glasses.
    claimed_at = Column(Integer, nullable=False, default=0)

    query = db.session.query_property()

    def __init__(self, nfc_uid='', label='', capacity_ml=0, created_at=0):
        self.nfc_uid = nfc_uid
        self.label = label
        self.capacity_ml = capacity_ml
        self.retired = False
        self.created_at = created_at
        self.user_id = None
        self.claimed_at = 0

    def __repr__(self):
        return "<Glass(%s,'%s')>" % (self.id or -1, self.label or self.nfc_uid)
