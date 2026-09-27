# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Float, ForeignKey, Index, Integer


class Refill(db.Model):
    """A vessel was filled, at a moment, with something, at a price.

    What was true at the time rather than a pointer to what is true now,
    following `PourIngredient`: the volume and the price are copied onto the
    row, so juice re-priced next month does not rewrite what tonight cost.

    Every column but the first can be null or zero and the row is still worth
    having. A fill nobody priced is still the machine being told the vessel has
    liquid in it, which is the number the pour arithmetic counts down from.

    It lived in `container.py` and pointed at a `container`. That table folded
    into `vessel` -- see model/vessel.py -- so this points at a vessel now, and
    the same row records a bottle put on a pump and three cartons decanted into
    a jug.
    """

    __tablename__ = 'refill'
    id = Column(Integer, primary_key=True)
    #: The vessel that was filled. Always set, and nullable only because it
    #: is on every machine -- see test_models_match_the_migration.
    vessel_id = Column(Integer, ForeignKey('vessel.id'), nullable=True)
    #: Which pump it was standing on. Null for one filled off the machine.
    dispenser_id = Column(Integer, ForeignKey('dispenser.id'), nullable=True)
    #: What it was filled with, as of then. A vessel that gets repurposed does
    #: not rewrite what it used to hold.
    ingredient_id = Column(Integer, ForeignKey('ingredient.id'), nullable=True)
    #: How much went in. Not the vessel's capacity: three litres of juice in a
    #: four-litre jug is a fill of 3000, and it is this number the price below
    #: is divided by.
    volume_ml = Column(Float, nullable=False, default=0, server_default='0')
    #: What the vessel holds when full, as it stood. Kept beside the volume
    #: because "filled to 3 of its 4 litres" is a different fact from "filled
    #: 3 litres", and a report reading this later cannot tell them apart from
    #: the volume alone.
    #:
    #: Null where the vessel was unmeasured at the time, which is not the same
    #: as a vessel that held nothing -- and left NOT NULL the two would be
    #: written down identically and never be told apart again.
    capacity_ml = Column(Float, nullable=True)
    #: What that much of it cost.
    cost = Column(Float, nullable=False, default=0, server_default='0')
    at = Column(Integer, nullable=False, default=0, server_default='0')
    #: Who did it, when the machine knows. Null for a fill by a browser nobody
    #: was logged into, which is the ordinary state of the bar tablet.
    by_user_id = Column(Integer, ForeignKey('user.id'), nullable=True)

    query = db.session.query_property()

    def __init__(self, vessel_id=0, dispenser_id=None, ingredient_id=None,
                 volume_ml=0, capacity_ml=None, cost=0, at=0, by_user_id=None):
        self.vessel_id = vessel_id
        self.dispenser_id = dispenser_id
        self.ingredient_id = ingredient_id
        self.volume_ml = volume_ml
        self.capacity_ml = capacity_ml or None
        self.cost = cost
        self.at = at
        self.by_user_id = by_user_id

    def __repr__(self):
        return "<Refill(%s,vessel %s,at %s)>" % (
            self.id or -1, self.vessel_id, self.at)


# A vessel's fills in order, which is how its history and its price are read.
Index('ix_refill_vessel', Refill.vessel_id, Refill.at)
