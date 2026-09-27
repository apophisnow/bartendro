# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Float, Integer, UnicodeText, UniqueConstraint


class VesselType(db.Model):
    """A shape of vessel the bar keeps: rocks, coupe, 4 L Cambro.

    Exists to save typing. A bar entering a crate of tumblers should say
    "rocks, 300 ml" once and then tap forty tags, rather than filling in a
    capacity forty times and getting one of them wrong. The same is true of six
    mason jars destined for the pumps, which is why there is one shapes table
    rather than one per role -- see model/vessel.py.

    Everything here is a default, stamped onto a vessel when it is entered, and
    none of it is read again after. A vessel keeps its own figures, so an odd
    one can be corrected without inventing a shape for it, and re-measuring a
    shape later does not silently resize forty vessels already on the shelf.
    """

    __tablename__ = 'vessel_type'
    __table_args__ = (UniqueConstraint('name', name='vessel_type_name_undx'),)
    id = Column(Integer, primary_key=True)
    #: "Rocks", "Coupe". Unique, because two types with one name is two
    #: answers to the same question.
    name = Column(UnicodeText, nullable=False)
    #: Filled to the brim, in ml. Null means nobody has measured one, and a
    #: vessel entered as this shape is left unmeasured rather than given a 0.
    capacity_ml = Column(Integer, nullable=True)
    # Where a vessel of this shape reads as low and as empty, in ml. Both 0 for
    # the house rule -- see LOW_FRACTION and OUT_ML in levels.py.
    #
    # Only meaningful for one standing on a pump, and still a fact about the
    # shape rather than about the role: what a tube leaves behind depends on
    # the shape of the bottom and where the tube sits in it, which is the same
    # for every Cambro the bar owns. Saying it once per shape beats saying it
    # per jar, which is the whole argument for this table.
    low_ml = Column(Float, nullable=False, default=0, server_default='0')
    out_ml = Column(Float, nullable=False, default=0, server_default='0')
    created_at = Column(Integer, nullable=False, default=0, server_default='0')

    query = db.session.query_property()

    def __init__(self, name='', capacity_ml=None, created_at=0, low_ml=0,
                 out_ml=0):
        self.name = name
        self.capacity_ml = capacity_ml or None
        self.low_ml = low_ml
        self.out_ml = out_ml
        self.created_at = created_at

    def __repr__(self):
        return "<VesselType(%s,'%s')>" % (self.id or -1, self.name)
