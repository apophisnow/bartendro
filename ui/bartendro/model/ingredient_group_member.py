# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, ForeignKey


class IngredientGroupMember(db.Model):
    """One product that satisfies a substitution class.

    `sequence` is the preference order: the lowest-numbered loaded member is
    the one poured when a recipe asks for the abstract ingredient.
    """

    __tablename__ = 'ingredient_group_member'
    id = Column(Integer, primary_key=True)
    ingredient_group_id = Column(Integer, ForeignKey('ingredient_group.id'), nullable=False)
    ingredient_id = Column(Integer, ForeignKey('ingredient.id'), nullable=False)
    sequence = Column(Integer, default=0)

    query = db.session.query_property()

    def __init__(self, group=None, ingredient=None, sequence=0):
        if group is not None:
            self.ingredient_group = group
            self.ingredient_group_id = group.id
        if ingredient is not None:
            self.ingredient = ingredient
            self.ingredient_id = ingredient.id
        self.sequence = sequence

    def __repr__(self):
        return "<IngredientGroupMember(%d,IngredientGroup(%d),<Ingredient>(%d),%d)>" % (self.id or -1,
                                                                        self.ingredient_group_id,
                                                                        self.ingredient.id or -1,
                                                                        self.sequence
                                                                        )
