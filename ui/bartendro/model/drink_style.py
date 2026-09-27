# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Boolean, Column, Integer, UnicodeText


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
    sort_order = Column(Integer, default=0, server_default='0')
    # Whether the menu draws it. Off takes its drinks with it -- they are on
    # the menu because this section is, and there is nowhere else they appear.
    # Which is why it is not the same act as deleting the section: that unfiles
    # every drink under it, and Tiki comes back in June.
    shown = Column(Boolean, nullable=False, default=True, server_default='1')

    query = db.session.query_property()

    def __init__(self, name='', sort_order=0, shown=True):
        self.name = name
        self.sort_order = sort_order
        self.shown = shown

    def json(self):
        return {'id': self.id, 'name': self.name,
                'sort_order': self.sort_order or 0,
                'shown': bool(self.shown)}

    def __repr__(self):
        return "<DrinkStyle(%s,'%s')>" % (self.id or -1, self.name)
