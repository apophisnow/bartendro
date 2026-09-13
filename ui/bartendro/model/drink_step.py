# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, UnicodeText, ForeignKey, Index


class DrinkStep(db.Model):
    """One instruction in a recipe's method.

    A recipe is a procedure, not just a list of amounts: ice, stirring,
    straining and garnishing are all steps the machine cannot perform. Steps
    are ordered by `seq`, and ingredients point at the step that consumes them.
    """

    __tablename__ = 'drink_step'
    id = Column(Integer, primary_key=True)
    drink_id = Column(Integer, ForeignKey('drink.id'), nullable=False)
    seq = Column(Integer, nullable=False)
    text = Column(UnicodeText, nullable=False)

    query = db.session.query_property()

    def __init__(self, drink=None, seq=1, text=''):
        if drink is not None:
            self.drink = drink
            self.drink_id = drink.id
        self.seq = seq
        self.text = text

    def json(self):
        return {
            'id': self.id,
            'seq': self.seq,
            'text': self.text,
        }

    def __repr__(self):
        return "<DrinkStep(%s, %s: %s)>" % (self.id or -1, self.seq, self.text[:40])


# Every read of a recipe's method asks for one drink's steps in order.
Index('drink_step_drink_ndx', DrinkStep.drink_id, DrinkStep.seq)
