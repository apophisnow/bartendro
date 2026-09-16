# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, ForeignKey, Integer, UnicodeText


#: On the shelf or in somebody's hand: a guest may tap it and it counts as
#: stock.
IN_SERVICE = 'in'
#: In the dishwasher or the sink. Out of circulation for the evening and back
#: by the next one.
WASHING = 'washing'
#: Out of circulation for good. Reached by tapping a glass, which means it
#: broke -- a lost one cannot be tapped, and is marked from the list when
#: somebody notices it has not come back. Still a row either way, because the
#: drinks poured into it happened.
GONE = 'gone'

SERVICE_STATES = (IN_SERVICE, WASHING, GONE)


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
    # The tag in its base is a row in `tag`, not a column here: a uid has to
    # be unique across glasses and wristbands together, and a number kept in
    # two tables is unique in each and ambiguous between them. `nfc_uid`
    # below still reads as it always did.
    #: What is printed on it, if anything -- "7", "the tall one". For staff.
    label = Column(UnicodeText, nullable=False, default='')
    #: Filled to the brim, in ml. What a pour can be measured against, so the
    #: machine can refuse to put 300 ml into a 250 ml glass.
    capacity_ml = Column(Integer, nullable=False, default=0)
    #: The shape it is, or null for one entered before types existed. Only a
    #: default for the capacity above and a way to count the shelf by shape --
    #: nothing at pour time reads it.
    type_id = Column(Integer, ForeignKey('glass_type.id'), nullable=True)
    #: Whether it is available to be picked up, and if not, why. One of
    #: SERVICE_STATES below. Kept rather than deleted whatever the answer, so
    #: the pours attributed to it stay attributed.
    service = Column(UnicodeText, nullable=False, default='in')
    created_at = Column(Integer, nullable=False, default=0)

    #: Who is drinking out of it. Null when nobody is.
    user_id = Column(Integer, ForeignKey('user.id'), nullable=True)
    #: When they picked it up. See CLAIM_SECONDS in view/ws/glass.py: a claim
    #: older than that is treated as nobody's, because a party ends and nobody
    #: goes round releasing glasses.
    claimed_at = Column(Integer, nullable=False, default=0)

    query = db.session.query_property()

    def __init__(self, nfc_uid='', label='', capacity_ml=0, created_at=0,
                 type_id=None):
        # Imported here rather than at the top: tag.py is about glasses and
        # users both, and importing it from either at module level orders the
        # two by hand.
        from bartendro.model.tag import Tag

        self.tag = Tag(nfc_uid, created_at=created_at)
        self.label = label
        self.capacity_ml = capacity_ml
        self.type_id = type_id
        self.service = IN_SERVICE
        self.created_at = created_at
        self.user_id = None
        self.claimed_at = 0

    @property
    def nfc_uid(self):
        """The tag in its base, as the reader reports it."""
        return self.tag.uid if self.tag else ''

    def __repr__(self):
        return "<Glass(%s,'%s')>" % (self.id or -1, self.label or self.nfc_uid)
