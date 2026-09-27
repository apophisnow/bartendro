# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Float, ForeignKey, Integer, UnicodeText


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


class Vessel(db.Model):
    """A thing that holds liquid: a glass in somebody's hand, or a jug on a pump.

    One table, because the difference between the two is what the vessel is
    doing rather than what it is -- the same argument `User` makes for holding
    three roles. A mason jar is a glass when somebody drinks out of it and a
    reservoir when it is standing on pump 5, and a bar that uses it for both
    should not have to enter it twice.

    There was a second table, `container`, for the ones on pumps. It carried
    its own tag, its own label, its own capacity, and would have needed its own
    shapes -- a copy of `vessel_type` -- and its own crate-tapping flow.

    It folded into this one before the migrations were squashed, so there is no
    separate migration to read about it in: `0001` takes the 2013 schema
    straight to this one, and the thirty-odd steps in between are gone. This
    docstring is the record. Everywhere else that wants the argument points
    here rather than at a revision number nothing can resolve.

    **What a vessel is, is derived from what points at it.** A dispenser
    pointing at it means it is on a pump; `user_id` means somebody is holding
    it; neither means it is on the shelf. Never stored, so there is no flag to
    forget to clear and no way for a shape being edited to reclassify forty
    jars. The three are mutually exclusive physically, and the claim path
    enforces it: a vessel standing on a pump cannot be picked up.

    Durable inventory, not a person: a glass outlives whoever is drinking from
    it, goes through the dishwasher, and comes back to the next party. Who is
    holding it is temporary, which is what `claimed_at` is for -- a claim
    nobody released goes stale on its own, so glass 7 does not still belong to
    last week's Karl.

    Rows are preloaded from the tags themselves, so a swipe of an unknown tag
    is a glass nobody has entered yet rather than an error.
    """

    __tablename__ = 'vessel'
    id = Column(Integer, primary_key=True)
    # The tag in its base is a row in `tag`, not a column here: a uid has to
    # be unique across glasses and wristbands together, and a number kept in
    # two tables is unique in each and ambiguous between them. `nfc_uid`
    # below still reads as it always did.
    #: What is printed on it, if anything -- "7", "the tall one". For staff.
    label = Column(UnicodeText, nullable=False, default='', server_default='')
    #: Filled to the brim, in ml, or **null for one nobody has measured**.
    #:
    #: What a pour is measured against, so the machine can refuse to put 300 ml
    #: into a 250 ml glass. Null means it does not: no ceiling on a glass, and
    #: on a pump no counting at all -- an unmeasured vessel is *unlimited*, and
    #: never reads empty because of what is in it. A liquid level sensor can
    #: still call that bottle empty; see levels.py, where a sweep wins wherever
    #: the sensors are on.
    #:
    #: Null rather than 0, which is what this was and which had to mean the
    #: same thing. Two halves of one endpoint pair disagreed about whether a 0
    #: in a body was "no size" or "did not say", and there is no such thing as
    #: a vessel that genuinely holds nothing.
    capacity_ml = Column(Integer, nullable=True)
    #: The shape it is, or null for one entered before types existed. Only a
    #: default for the capacity above and a way to count the shelf by shape --
    #: nothing at pour time reads it. No foreign key, as on every machine: the
    #: column arrived in a table rebuild that carried none, and `Vessel.type`
    #: states its join instead.
    type_id = Column(Integer, nullable=True)
    #: Whether it is available to be picked up, and if not, why. One of
    #: SERVICE_STATES below. Kept rather than deleted whatever the answer, so
    #: the pours attributed to it stay attributed.
    service = Column(UnicodeText, nullable=False, default='in', server_default='in')
    created_at = Column(Integer, nullable=False, default=0, server_default='0')

    #: Who is drinking out of it. Null when nobody is.
    user_id = Column(Integer, ForeignKey('user.id'), nullable=True)
    #: When they picked it up. See CLAIM_SECONDS in view/ws/vessel.py: a claim
    #: older than that is treated as nobody's, because a party ends and nobody
    #: goes round releasing glasses.
    claimed_at = Column(Integer, nullable=False, default=0, server_default='0')

    # --- what is in it, for a vessel standing on a pump ----------------------
    #
    # All null or zero for a glass somebody drinks out of, and they stay with
    # the vessel when it comes off a pump: a jug taken off pump 3 still has two
    # litres of orange juice in it. What makes it a pump vessel is a dispenser
    # pointing at it, and nothing here.

    #: What it holds. Null for one nobody has said yet.
    ingredient_id = Column(Integer, ForeignKey('ingredient.id'), nullable=True)
    #: What is believed to be left, counted down from a fill rather than
    #: measured. See bartendro/levels.py.
    remaining_ml = Column(Float, nullable=False, default=0, server_default='0')
    #: How much actually went in at the last fill, which is not the capacity.
    #: Three litres of juice in a four-litre jug is a fill of 3000, and pricing
    #: it against 4000 would make every drink out of it a quarter too cheap.
    #: 0 means nobody has filled it.
    filled_ml = Column(Float, nullable=False, default=0, server_default='0')
    #: What that fill cost, in whatever currency the bar counts in. Separate
    #: from `ingredient.bottle_cost` because two pumps of the same gin can have
    #: been bought at different prices, and because a decanted jug cost
    #: whatever went into it. 0 means nobody has said.
    cost = Column(Float, nullable=False, default=0, server_default='0')

    # Where this vessel reads as low and where it reads as empty, in ml. Both
    # 0 for the house rule -- see LOW_FRACTION and OUT_ML in levels.py.
    #
    # Facts about the object, which is why they are here and not only in that
    # file. What a tube leaves behind depends on the shape of the bottom and
    # where the tube sits; how much warning "low" should give depends on how
    # fast the bar gets through it. A house rule cannot know either, and on a
    # small vessel it does not leave the two room to differ: a fifth of a
    # 200 ml bottle is under the dregs of most of them.
    #: Under this much left, it reads as low. 0 uses the house rule.
    low_ml = Column(Float, nullable=False, default=0, server_default='0')
    #: At or under this much left, it reads as empty. 0 uses the house rule.
    out_ml = Column(Float, nullable=False, default=0, server_default='0')

    query = db.session.query_property()

    def __init__(self, nfc_uid='', label='', capacity_ml=None, created_at=0,
                 type_id=None, ingredient_id=None, cost=0, low_ml=0,
                 out_ml=0):
        # Imported here rather than at the top: tag.py is about glasses and
        # users both, and importing it from either at module level orders the
        # two by hand.
        from bartendro.model.tag import Tag

        self.tag = Tag(nfc_uid, created_at=created_at)
        self.label = label
        # 0 is stored as null, so the column has one spelling of
        # "unmeasured" rather than two. Callers that pass a positional 0 --
        # tests, a shape with no size -- mean the same thing as a caller that
        # passes nothing, and a query asking `IS NULL` should find both.
        self.capacity_ml = capacity_ml or None
        self.type_id = type_id
        self.service = IN_SERVICE
        self.created_at = created_at
        self.user_id = None
        self.claimed_at = 0
        self.ingredient_id = ingredient_id
        self.remaining_ml = 0
        self.filled_ml = 0
        self.cost = cost
        self.low_ml = low_ml
        self.out_ml = out_ml

    @property
    def nfc_uid(self):
        """The tag in its base, as the reader reports it."""
        return self.tag.uid if self.tag else ''

    @property
    def cost_per_ml(self):
        """What one millilitre out of this vessel costs, or None.

        Against what went in rather than against what the vessel holds, which
        are the same number for a bottle filled to its neck and are not for a
        jug somebody decanted three cartons into.

        None rather than 0, for the reason `Ingredient.cost_per_ml` gives: a
        vessel nobody has priced and one that was genuinely free are different
        answers, and a total that treats the first as the second is a total
        nobody should trust.
        """
        if not self.filled_ml or not self.cost:
            return None
        return float(self.cost) / float(self.filled_ml)

    def __repr__(self):
        return "<Vessel(%s,'%s')>" % (self.id or -1, self.label or self.nfc_uid)
