# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, UnicodeText, UniqueConstraint, Index

INGREDIENT_TYPE_UNKNOWN = 0
INGREDIENT_TYPE_ALCOHOL = 1
INGREDIENT_TYPE_TART = 2
INGREDIENT_TYPE_SWEET = 3
INGREDIENT_TYPE_EXTERNAL = 4
ingredient_types = [
               (0, "Unknown"),
               (1, "Alcohol"),
               (2, "Tart"),
               (3, "Sweet"),
               (4, "External")
              ]


class Ingredient(db.Model):
    """
    Information about a ingredient. e.g. water, vodka, grandine, bailies, oj
    """

    __tablename__ = 'ingredient'
    id = Column(Integer, primary_key=True)
    name = Column(UnicodeText, nullable=False)
    brand = Column(UnicodeText, nullable=True)
    desc = Column(UnicodeText, nullable=False)
    abv = Column(Integer, default=0)
    type = Column(Integer, default=0)
    # A picture that reads on a light card and one that reads on a dark
    # one; either may be blank and the other stands in.
    image_light = Column(UnicodeText, default='')
    image_dark = Column(UnicodeText, default='')

    # add unique constraint for name
    UniqueConstraint('name', name='ingredient_name_undx')

    query = db.session.query_property()

    def __init__(self, name='', brand='', desc='', abv=0, type=0, data=None):
        if data:
            self.update(data)
            return
        self.name = name
        self.brand = brand
        self.desc = desc
        self.abv = abv
        self.type = type

    def update(self, data):
        self.name = data['name']
        self.desc = data['desc']
        self.brand = data['brand']
        self.abv = int(data['abv'])
        self.type = int(data['type'])

    @property
    def is_abstract(self):
        """True when this ingredient heads a substitution class.

        An abstract ingredient is one a recipe asks for by category -- Vodka,
        Bourbon -- and which a loaded product stands in for.
        """
        return bool(self.heads_groups)

    def __repr__(self):
        return "<Ingredient('%s','%s')>" % (self.id, self.name)


Index('ingredient_name_ndx', Ingredient.name)
