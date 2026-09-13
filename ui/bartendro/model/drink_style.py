# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, UnicodeText


class DrinkStyle(db.Model):
    """A section of the menu: Classics, Tiki, Shots.

    One level deep on purpose. A menu groups drinks; it does not file them
    inside each other the way an ingredient tree does, and nobody has ever
    wanted a sub-heading under Tiki.
    """

    __tablename__ = 'drink_style'
    id = Column(Integer, primary_key=True)
    name = Column(UnicodeText, nullable=False)
    # Where this section sits on the menu. Lowest first.
    sort_order = Column(Integer, default=0)

    query = db.session.query_property()

    def __init__(self, name='', sort_order=0):
        self.name = name
        self.sort_order = sort_order

    def json(self):
        return {'id': self.id, 'name': self.name, 'sort_order': self.sort_order or 0}

    def __repr__(self):
        return "<DrinkStyle(%s,'%s')>" % (self.id or -1, self.name)
