# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import (Column, Float, Integer, UnicodeText, UniqueConstraint,
                        Index, Boolean, ForeignKey)

# What an ingredient contributes to a drink -- what it tastes of and whether it
# carries alcohol. Whether anyone pumps it is a separate question; see
# `external` on the model below.
CHARACTER_UNKNOWN = 0
CHARACTER_ALCOHOL = 1
CHARACTER_TART = 2
CHARACTER_SWEET = 3
# 4 was External before it became a column of its own. Left retired rather than
# reused: a database stepped back to 0006 would otherwise read every bitter as
# something nobody pumps.
CHARACTER_BITTER = 5
# Contributes nothing to the drink but the look and smell of it. Kept here
# rather than inferred from the unit, because a sugar cube is also counted in
# pieces and is muddled in rather than perched on the rim.
CHARACTER_GARNISH = 6
ingredient_characters = [
               (0, "Unknown"),
               (1, "Alcohol"),
               (2, "Tart"),
               (3, "Sweet"),
               (5, "Bitter"),
               (6, "Garnish"),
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
    character = Column(Integer, default=0)
    # A picture that reads on a light card and one that reads on a dark
    # one; either may be blank and the other stands in.
    image_light = Column(UnicodeText, default='')
    image_dark = Column(UnicodeText, default='')

    # Nobody pumps this one: an egg white, a sprig of mint, or a bottle that
    # is on the bar but not plumbed in. The mixer skips it and never counts it
    # against a drink's availability, while character still says what it tastes
    # like, so the amounts a person is asked for stay right.
    external = Column(Boolean, default=False)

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

    # Kept off the shots list by hand. The list already drops what has no
    # alcohol in it and what the shelf files as bitters, which covers most of
    # the machine -- this is for the rest: the syrup that happens to be 20%,
    # the liqueur that belongs in a drink and nowhere near a glass on its own.
    # Somebody standing behind the bar knows which those are and there is no
    # rule that will work it out for them, so this is a switch rather than an
    # inference.
    exclude_from_shots = Column(Boolean, nullable=False, default=False)

    # --- what the bottle costs ----------------------------------------------
    #
    # Deliberately not an inventory system. Two numbers describe the bottle
    # standing on the machine right now; dividing one by the other gives a
    # price per millilitre, and every pour writes down what it cost at the
    # moment it happened. That is the whole model.
    #
    # It answers the question that made this worth having -- the same bottle
    # bought again at a different price. Loading the new one means putting the
    # new price here, which changes what future pours are charged and leaves
    # what has already been poured recorded at what it actually cost. No
    # purchase ledger, no stock level, no depletion: those are a different
    # program, and this one only has to be able to add up a party.

    #: What a full bottle of it holds. 0 means nobody has said.
    bottle_ml = Column(Float, nullable=False, default=0)
    #: What that bottle cost, in whatever currency the bar is counting in --
    #: there is one bar and it buys in one place. 0 means nobody has said.
    bottle_cost = Column(Float, nullable=False, default=0)
    #: When that price was last set, so the ingredient list can say how stale
    #: it is. 0 for never.
    bottle_priced_at = Column(Integer, nullable=False, default=0)

    # add unique constraint for name
    UniqueConstraint('name', name='ingredient_name_undx')

    query = db.session.query_property()

    def __init__(self, name='', brand='', desc='', abv=0, character=0, data=None):
        if data:
            self.update(data)
            return
        self.name = name
        self.brand = brand
        self.desc = desc
        self.abv = abv
        self.character = character
        self.bottle_ml = 0
        self.bottle_cost = 0
        self.bottle_priced_at = 0

    @property
    def cost_per_ml(self):
        """What one millilitre of this costs, or None if nobody has said.

        None rather than 0: an ingredient nobody has priced and one that is
        genuinely free are different answers, and a total that silently treats
        the first as the second is a total nobody should trust.
        """
        if not self.bottle_ml or not self.bottle_cost:
            return None
        return float(self.bottle_cost) / float(self.bottle_ml)

    def update(self, data):
        self.name = data['name']
        self.desc = data['desc']
        self.brand = data['brand']
        self.abv = int(data['abv'])
        self.character = int(data['character'])
        if 'external' in data:
            self.external = bool(data['external'])
        if self.character == CHARACTER_GARNISH:
            self.external = True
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
