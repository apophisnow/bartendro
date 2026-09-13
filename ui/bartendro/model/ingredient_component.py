# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Float, ForeignKey, Index, Integer


class IngredientComponent(db.Model):
    """One thing that goes into making another.

    Sweet and sour is two parts simple syrup and two parts citrus. The parts
    are relative and nothing else: the recipe asking for it sets the volume,
    and the same rows answer for 30 ml and for 45 ml.
    """

    __tablename__ = 'ingredient_component'
    id = Column(Integer, primary_key=True)
    ingredient_id = Column(Integer, ForeignKey('ingredient.id'), nullable=False)
    component_id = Column(Integer, ForeignKey('ingredient.id'), nullable=False)
    parts = Column(Float, default=1)
    # Rows sharing a group are alternatives to each other: they divide the
    # group's combined share between whichever of them are loaded, weighted by
    # their own parts. Lemon and lime sharing two parts is one each when both
    # are plumbed in and two of whichever one is. Zero stands alone.
    share_group = Column(Integer, default=0)
    sequence = Column(Integer, default=0)

    query = db.session.query_property()

    def __init__(self, ingredient_id=None, component_id=None, parts=1,
                 share_group=0, sequence=0):
        self.ingredient_id = ingredient_id
        self.component_id = component_id
        self.parts = float(parts)
        self.share_group = int(share_group or 0)
        self.sequence = int(sequence)

    def json(self):
        return {
            'component_id': self.component_id,
            'parts': self.parts,
            'share_group': self.share_group or 0,
            'sequence': self.sequence or 0,
        }

    def __repr__(self):
        return "<IngredientComponent(%s of %s)>" % (self.component_id, self.ingredient_id)


Index('ingredient_component_ndx', IngredientComponent.ingredient_id)
