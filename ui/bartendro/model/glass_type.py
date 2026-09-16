# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, UnicodeText


class GlassType(db.Model):
    """A shape of glass the bar keeps: rocks, coupe, highball.

    Exists to save typing. A bar entering a crate of tumblers should say
    "rocks, 300 ml" once and then tap forty tags, rather than filling in a
    capacity forty times and getting one of them wrong.

    The capacity here is a default, stamped onto a glass when it is entered.
    It is not read at pour time: a glass keeps its own figure, so an odd one
    can be corrected without inventing a type for it, and changing this later
    does not silently re-measure forty glasses already on the shelf.
    """

    __tablename__ = 'glass_type'
    id = Column(Integer, primary_key=True)
    #: "Rocks", "Coupe". Unique, because two types with one name is two
    #: answers to the same question.
    name = Column(UnicodeText, nullable=False, unique=True)
    #: Filled to the brim, in ml. 0 means nobody has measured one.
    capacity_ml = Column(Integer, nullable=False, default=0)
    created_at = Column(Integer, nullable=False, default=0)

    query = db.session.query_property()

    def __init__(self, name='', capacity_ml=0, created_at=0):
        self.name = name
        self.capacity_ml = capacity_ml
        self.created_at = created_at

    def __repr__(self):
        return "<GlassType(%s,'%s')>" % (self.id or -1, self.name)
