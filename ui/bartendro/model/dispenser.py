# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, ForeignKey, Index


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
    # A `vessel` row, because a tagged vessel is a tagged vessel whether
    # somebody drinks out of it or a tube goes into it -- see model/vessel.py.
    # This pointer is also what *makes* it a pump vessel: the role is derived
    # from here rather than stored on the vessel.
    #
    # `ingredient_id` above stays the source of truth for what pours from here.
    # The mixer, availability and composition all read it, none of them needs
    # to know a vessel exists, and scanning one writes both -- so the pour path
    # is untouched by any of this.
    #
    # Unique because a vessel stands on one pump -- `dispenser_vessel_undx`,
    # below. Nullable columns can repeat NULL in SQLite, so it constrains the
    # vessels and not the empties.
    vessel_id = Column(Integer, ForeignKey('vessel.id', name='dispenser_vessel_fk'),
                       nullable=True)
    # Raw reading from the liquid level sensor.
    level_reading = Column(Integer, default=0, server_default='0')
    # Tri-state derived from the reading: LEVEL_OUT / LEVEL_OK / LEVEL_LOW.
    level_state = Column(Integer, default=0, server_default='0')

    query = db.session.query_property()

    def __init__(self, ingredient, level_reading=0):
        self.ingredient = ingredient
        self.ingredient_id = ingredient.id
        self.level_reading = level_reading

    def json(self):
        return {
            'id': self.id,
            'ingredient_id': self.ingredient_id,
            'vessel_id': self.vessel_id,
            'level_reading': self.level_reading,
            'level_state': self.level_state,
        }

    def __repr__(self):
        return "<Dispenser('%s','%s')>" % (self.id, self.ingredient_id)


Index('dispenser_vessel_undx', Dispenser.vessel_id, unique=True)
