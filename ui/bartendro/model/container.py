# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, UnicodeText


class Container(db.Model):
    """A vessel with a tag on it, standing on a pump.

    The physical thing rather than what is in it: a two-litre jug, a spirit
    bottle, the carton somebody decanted the juice into. What it holds is
    `ingredient_id` and can change; the vessel is the same vessel.

    Which is the whole reason it is a row of its own rather than more columns
    on `dispenser`. A bar has more vessels than pumps -- the spare bottle of
    gin is a container before it is anywhere near a pump -- and the act this
    exists for is holding one against a reader, which needs something for the
    tag to point at.

    The tag is a row in `tag`, the way a glass's is, so a number means one
    thing across the whole machine. See model/tag.py.

    Retired rather than deleted, like everything a refill might point at: a
    bottle that got broken stops answering without taking its history with it.
    """

    __tablename__ = 'container'
    id = Column(Integer, primary_key=True)
    #: What is written on it, if anything -- "the big jug", "gin 2". For staff
    #: reading a list; the tag is what identifies it.
    label = Column(UnicodeText, nullable=False, default='')
    #: What it holds. Null for one nobody has said yet, which is the state a
    #: vessel is in between being entered and being put on a pump.
    ingredient_id = Column(Integer, ForeignKey('ingredient.id'), nullable=True)
    #: Full to the top, in ml. 0 means nobody has said, and the arithmetic
    #: below has nothing to work from.
    capacity_ml = Column(Float, nullable=False, default=0)
    #: What is believed to be left, counted down from a refill rather than
    #: measured. A refill sets it to the capacity above; every pour takes off
    #: what it served. See bartendro/levels.py.
    remaining_ml = Column(Float, nullable=False, default=0)

    # Where this vessel reads as low and where it reads as empty, in ml. Both
    # 0 for the house rule, which is what everything is until somebody says
    # otherwise -- see LOW_FRACTION and OUT_ML in levels.py.
    #
    # Here rather than only in that file because a vessel is a physical object
    # and these are facts about the object. The dregs a pump cannot reach
    # depend on the shape of the bottom and where the tube sits; how much
    # warning "low" should give depends on how quickly the bar gets through it
    # and how far away the spare is. A house rule cannot know either, and on a
    # small vessel it does not even leave room for the two to differ: a fifth
    # of a 200 ml bottle is under the dregs of most of them, so it would go
    # straight from full to empty with no warning in between.
    #: Under this much left, the vessel reads as low. 0 uses the house rule.
    low_ml = Column(Float, nullable=False, default=0)
    #: At or under this much left, it reads as empty. 0 uses the house rule.
    out_ml = Column(Float, nullable=False, default=0)
    #: What this vessel's contents cost, in whatever currency the bar counts
    #: in. Separate from `ingredient.bottle_cost` because two pumps of the same
    #: gin can have been bought at different prices, and the bottle is what was
    #: bought. 0 means nobody has said.
    cost = Column(Float, nullable=False, default=0)
    created_at = Column(Integer, nullable=False, default=0)
    #: Stops answering, keeps its history.
    retired = Column(Boolean, nullable=False, default=False)

    query = db.session.query_property()

    def __init__(self, nfc_uid='', label='', ingredient_id=None,
                 capacity_ml=0, cost=0, created_at=0, low_ml=0, out_ml=0):
        # Imported here rather than at the top, as glass.py does and for the
        # same reason: tag.py is about three things at once, and importing it
        # from any of them at module level orders them by hand.
        from bartendro.model.tag import Tag

        self.tag = Tag(nfc_uid, created_at=created_at)
        self.label = label
        self.ingredient_id = ingredient_id
        self.capacity_ml = capacity_ml
        self.remaining_ml = 0
        self.low_ml = low_ml
        self.out_ml = out_ml
        self.cost = cost
        self.created_at = created_at
        self.retired = False

    @property
    def nfc_uid(self):
        """The tag on it, as the reader reports it."""
        return self.tag.uid if self.tag else ''

    @property
    def cost_per_ml(self):
        """What one millilitre out of this vessel costs, or None.

        None rather than 0, for the reason `Ingredient.cost_per_ml` gives: a
        bottle nobody has priced and one that was genuinely free are different
        answers, and a total that treats the first as the second is a total
        nobody should trust.
        """
        if not self.capacity_ml or not self.cost:
            return None
        return float(self.cost) / float(self.capacity_ml)

    def __repr__(self):
        return "<Container(%s,'%s')>" % (self.id or -1,
                                         self.label or self.nfc_uid)


class Refill(db.Model):
    """A vessel was filled up, at a moment, on a pump.

    What was true at the time rather than a pointer to what is true now,
    following `PourIngredient`: the capacity and the price are copied onto the
    row, so a bottle re-priced in March does not rewrite what February cost.

    Every column but the first two can be null or zero, and the row is still
    worth having. A refill nobody priced is still the machine being told the
    vessel is full, which is the number the pour arithmetic counts down from.
    """

    __tablename__ = 'refill'
    id = Column(Integer, primary_key=True)
    container_id = Column(Integer, ForeignKey('container.id'), nullable=False)
    #: Which pump it went onto. Null for a vessel filled while off the machine.
    dispenser_id = Column(Integer, ForeignKey('dispenser.id'), nullable=True)
    #: What it was filled with, as of then. A vessel that gets repurposed does
    #: not rewrite what it used to hold.
    ingredient_id = Column(Integer, ForeignKey('ingredient.id'), nullable=True)
    #: The two snapshots. Both as they stood when this happened.
    capacity_ml = Column(Float, nullable=False, default=0)
    cost = Column(Float, nullable=False, default=0)
    at = Column(Integer, nullable=False, default=0)
    #: Who did it, when the machine knows. Null for a refill by a browser
    #: nobody was logged into, which is the ordinary state of the bar tablet.
    by_user_id = Column(Integer, ForeignKey('user.id'), nullable=True)

    query = db.session.query_property()

    def __init__(self, container_id=0, dispenser_id=None, ingredient_id=None,
                 capacity_ml=0, cost=0, at=0, by_user_id=None):
        self.container_id = container_id
        self.dispenser_id = dispenser_id
        self.ingredient_id = ingredient_id
        self.capacity_ml = capacity_ml
        self.cost = cost
        self.at = at
        self.by_user_id = by_user_id

    def __repr__(self):
        return "<Refill(%s,container %s,at %s)>" % (
            self.id or -1, self.container_id, self.at)
