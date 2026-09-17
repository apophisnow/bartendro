# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, ForeignKey


class Dispenser(db.Model):
    """
    Information about a dispenser
    """

    __tablename__ = 'dispenser'
    id = Column(Integer, primary_key=True)
    ingredient_id = Column(Integer, ForeignKey('ingredient.id'), nullable=False)
    # The vessel standing on this pump, when the bar tags them. Null is the
    # ordinary case and always will be: a bar that never scans one behaves
    # exactly as it always did.
    #
    # A `glass` row, because a tagged vessel is a tagged vessel whether
    # somebody drinks out of it or a tube goes into it -- see model/glass.py
    # and migration 0029. This pointer is also what *makes* it a pump vessel:
    # the role is derived from here rather than stored on the vessel.
    #
    # `ingredient_id` above stays the source of truth for what pours from here.
    # The mixer, availability and composition all read it, none of them needs
    # to know a vessel exists, and scanning one writes both -- so the pour path
    # is untouched by any of this.
    #
    # Unique because a vessel stands on one pump. Nullable columns can repeat
    # NULL in SQLite, so this constrains the vessels and not the empties.
    glass_id = Column(Integer, ForeignKey('glass.id'), nullable=True,
                      unique=True)
    # Raw reading from the liquid level sensor.
    level_reading = Column(Integer, default=0)
    # Tri-state derived from the reading: LEVEL_OUT / LEVEL_OK / LEVEL_LOW.
    level_state = Column(Integer, default=0)

    query = db.session.query_property()

    def __init__(self, ingredient, level_reading=0):
        self.ingredient = ingredient
        self.ingredient_id = ingredient.id
        self.level_reading = level_reading

    def json(self):
        return {
            'id': self.id,
            'ingredient_id': self.ingredient_id,
            'glass_id': self.glass_id,
            'level_reading': self.level_reading,
            'level_state': self.level_state,
        }

    def __repr__(self):
        return "<Dispenser('%s','%s')>" % (self.id, self.ingredient_id)
