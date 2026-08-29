# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, UnicodeText, ForeignKey


class IngredientGroup(db.Model):
    """A substitution class: one abstract ingredient and the products that satisfy it.

    Tito's, Smirnoff and Grey Goose all belong to the Vodka class, so a recipe
    calling for Vodka can be made from whichever of them is loaded. Membership
    is deliberate rather than inferred -- whether a bourbon may stand in for a
    rye is a bartender's judgement, not a fact about the bottle.
    """

    __tablename__ = 'ingredient_group'
    id = Column(Integer, primary_key=True)
    abstract_ingredient_id = Column(Integer, ForeignKey('ingredient.id'), nullable=False)
    name = Column(UnicodeText, nullable=False)

    query = db.session.query_property()

    def __init__(self, name='', abstract_ingredient=None):
        self.name = name
        if abstract_ingredient is not None:
            self.abstract_ingredient = abstract_ingredient
            self.abstract_ingredient_id = abstract_ingredient.id

    def json(self):
        return {
            'id': self.id,
            'name': self.name,
            'abstract_ingredient_id': self.abstract_ingredient_id,
            'members': [
                {'ingredient_id': m.ingredient_id,
                 'name': m.ingredient.name,
                 'sequence': m.sequence}
                for m in sorted(self.members, key=lambda m: m.sequence)
            ],
        }

    def __repr__(self):
        return "<IngredientGroup(%d,<Ingredient>(%d),'%s',%s)>" % (self.id or -1,
                                                         self.abstract_ingredient_id,
                                                         self.name,
                                                         " ".join(["<IngredientGroupMember>(%d)" % (m.id or -1) for m in self.members])
                                                         )
