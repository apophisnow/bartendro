# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, ForeignKey, UnicodeText


class Dispenser(db.Model):
    """
    Information about a dispenser
    """

    __tablename__ = 'dispenser'
    id = Column(Integer, primary_key=True)
    ingredient_id = Column(Integer, ForeignKey('ingredient.id'), nullable=False)
    # Raw reading from the liquid level sensor.
    level_reading = Column(Integer, default=0)
    # Tri-state derived from the reading: LEVEL_OUT / LEVEL_OK / LEVEL_LOW.
    level_state = Column(Integer, default=0)
    # "#rrggbb" for the pump's own light, matching the badge on screen. Blank
    # leaves the firmware's stock animations alone.
    led_color = Column(UnicodeText, default='')

    query = db.session.query_property()

    def __init__(self, ingredient, level_reading=0):
        self.ingredient = ingredient
        self.ingredient_id = ingredient.id
        self.level_reading = level_reading

    def json(self):
        return {
            'id': self.id,
            'ingredient_id': self.ingredient_id,
            'level_reading': self.level_reading,
            'level_state': self.level_state,
            'led_color': self.led_color or '',
        }

    def __repr__(self):
        return "<Dispenser('%s','%s')>" % (self.id, self.ingredient_id)
