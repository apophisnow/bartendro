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

    # A category is an ingredient a recipe can name and have something else
    # poured for: "Citrus Vodka" rather than the particular bottle loaded
    # tonight. It is a normal ingredient otherwise -- it can be assigned to a
    # dispenser and poured on its own if that is really what is loaded.
    is_category = Column(Boolean, default=False)
    # The category this sits under. Categories may sit under categories, so
    # Eagle Rare under Bourbon under Whiskey all resolve.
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
        if 'is_category' in data:
            self.is_category = bool(data['is_category'])
        if 'parent_id' in data:
            parent = int(data['parent_id'] or 0)
            # Nothing may be its own parent; the rest of the cycle check lives
            # in the save endpoint, which can see the other ingredients.
            self.parent_id = parent if parent and parent != self.id else None
        if 'substitute_rank' in data:
            self.substitute_rank = int(data['substitute_rank'] or 0)
        if 'can_substitute' in data:
            self.can_substitute = bool(data['can_substitute'])

    @property
    def is_abstract(self):
        """True when a recipe naming this may be poured with something else.

        Either it is marked a category, or -- for databases not yet migrated --
        it heads one of the old substitution groups.
        """
        return bool(self.is_category) or bool(getattr(self, 'heads_groups', None))

    def __repr__(self):
        return "<Ingredient('%s','%s')>" % (self.id, self.name)


Index('ingredient_name_ndx', Ingredient.name)
