# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import (Column, Integer, UnicodeText, UniqueConstraint, Index,
                        Boolean, ForeignKey)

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

    # What this sits under. Any ingredient may hold others, so "Citrus Vodka"
    # is just an ingredient that happens to have bottles filed beneath it --
    # nameable in a recipe, and pourable in its own right if that is really
    # what is loaded. Nesting goes as deep as it needs: Eagle Rare under
    # Bourbon under Whiskey all resolve.
    parent_id = Column(Integer, ForeignKey('ingredient.id'), nullable=True)
    # Preference order among siblings; lowest is reached for first.
    substitute_rank = Column(Integer, default=0)
    # Cleared for a bottle that should never stand in for its category.
    can_substitute = Column(Boolean, default=True)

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
        if 'parent_id' in data:
            parent = int(data['parent_id'] or 0)
            # Nothing may be its own parent; the rest of the cycle check lives
            # in the save endpoint, which can see the other ingredients.
            self.parent_id = parent if parent and parent != self.id else None
        if 'substitute_rank' in data:
            self.substitute_rank = int(data['substitute_rank'] or 0)
        if 'can_substitute' in data:
            self.can_substitute = bool(data['can_substitute'])

    def __repr__(self):
        return "<Ingredient('%s','%s')>" % (self.id, self.name)


Index('ingredient_name_ndx', Ingredient.name)
