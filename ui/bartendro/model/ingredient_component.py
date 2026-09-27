# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Float, ForeignKey, Index, Integer, String


# How the rows of a group relate to each other.
SHARE_AND = 'and'          # all of them, each with its own share
SHARE_OR = 'or'            # the first one loaded; the rest are fallbacks
SHARE_AND_OR = 'and_or'    # whichever are loaded, sharing between them
SHARE_MODES = (SHARE_AND, SHARE_OR, SHARE_AND_OR)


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
    parts = Column(Float, default=1, server_default='1')
    # Rows sharing a group are related to each other; share_mode says how.
    # Zero stands alone, which is what most components are.
    share_group = Column(Integer, default=0, server_default='0')
    # SHARE_AND   every row is needed, each with its own share
    # SHARE_OR    the first one loaded, at its own share; the rest are fallbacks
    # SHARE_AND_OR whichever are loaded divide the share between them
    share_mode = Column(String(8), default='and', server_default='and')
    sequence = Column(Integer, default=0, server_default='0')

    query = db.session.query_property()

    def __init__(self, ingredient_id=None, component_id=None, parts=1,
                 share_group=0, sequence=0, share_mode='and'):
        self.ingredient_id = ingredient_id
        self.component_id = component_id
        self.parts = float(parts)
        self.share_group = int(share_group or 0)
        self.share_mode = share_mode or SHARE_AND
        self.sequence = int(sequence)

    def json(self):
        return {
            'component_id': self.component_id,
            'parts': self.parts,
            'share_group': self.share_group or 0,
            'share_mode': self.share_mode or SHARE_AND,
            'sequence': self.sequence or 0,
        }

    def __repr__(self):
        return "<IngredientComponent(%s of %s)>" % (self.component_id, self.ingredient_id)


Index('ingredient_component_ndx', IngredientComponent.ingredient_id)
