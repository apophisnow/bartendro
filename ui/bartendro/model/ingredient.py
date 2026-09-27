# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Float, Integer, UnicodeText, Index, Boolean

# What an ingredient tastes of: a flavour axis and nothing else. `sweet` and
# `tart` are what the sweetness and tartness adjustments move.
#
# Nothing here answers what kind of bottle it is -- the thing a bar decides by
# looking at its own shelf -- which is TYPE_ below. The two were one field for
# a long time and could not both be answered by it; see `view/ws/drink.py` on
# Campari.
#
# `None` rather than `Unknown`, because it is not ignorance. Everybody knows
# what Cointreau tastes like; leaving this unset says the sweetness control
# should not reach for it, which is a decision and the ordinary one.
CHARACTER_NONE = 0
#: Retired. Alcohol is not a flavour, and putting it on this axis made every
#: bottle choose: a sweet liqueur marked Alcohol could not be moved by the
#: sweetness control, and marked Sweet it stopped counting as a spirit. What
#: carries alcohol is `abv`, which says so in a number and cannot be in two
#: minds. Left retired rather than reused, like 4 and 6 below.
CHARACTER_ALCOHOL = 1
CHARACTER_TART = 2
CHARACTER_SWEET = 3
# 4 was External before it became a column of its own. Left retired rather than
# reused: a database stepped back to 0006 would otherwise read every bitter as
# something nobody pumps.
CHARACTER_BITTER = 5
# 6 was Garnish before that became a kind of bottle rather than a flavour --
# see TYPE_GARNISH. Retired for the same reason 4 is: a database stepped back
# past 0023 must not read a mixer as something nobody pumps.
CHARACTER_GARNISH = 6
ingredient_characters = [
               (0, "None"),
               (2, "Tart"),
               (3, "Sweet"),
               (5, "Bitter"),
              ]

# What kind of bottle this is: the question a bar answers by looking at its own
# shelf, rather than by tasting anything.
#
# `character` could never answer it. Campari tastes bitter and is a perfectly
# good shot; two dashes of Angostura is a seasoning nobody drinks a measure of.
# Both are bitter and they are not the same kind of thing, so the shots list
# used to tell them apart by matching the word "bitters" in a name.
TYPE_UNKNOWN = 0
TYPE_ALCOHOL = 1
# Everything poured alongside the alcohol: juice, soda, syrup, cream, water.
TYPE_MIXER = 2
# A bottle that seasons a drink rather than filling it. Kept off the shots list
# for that reason and no other.
TYPE_BITTERS = 3
# Contributes nothing to the drink but the look and smell of it, and is never
# pumped -- which is why this one writes `external` on the row.
TYPE_GARNISH = 4
ingredient_types = [
               (0, "Unknown"),
               (1, "Alcohol"),
               (2, "Mixer"),
               (3, "Bitters"),
               (4, "Garnish"),
              ]


def pourable_when_cutoff(ingredient):
    """Whether this may be poured for somebody the bar has stopped serving.

    Nothing but the strength, which is the whole of the rule: a cutoff is
    about alcohol, and a bottle with none in it is not what anybody was cut
    off from. An allow-list was written here first and thrown away -- it could
    only have said "no" to something the cutoff had no reason to refuse, and
    every juice on the machine would have had to be ticked before a virgin
    drink could be poured.

    This also cannot be turned into a way round a cutoff: there is no flag to
    set on the gin.
    """
    return ingredient is not None and not (ingredient.abv or 0) > 0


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
    #: What it tastes of. Read by the pour arithmetic and nothing else.
    character = Column(Integer, default=0, server_default='0')
    #: What kind of bottle it is. Read by the shots list, by whether a thing is
    #: pumped at all, and by anything else that wants the shelf's answer rather
    #: than the palate's.
    type = Column(Integer, nullable=False, default=0, server_default='0')
    # A picture that reads on a light card and one that reads on a dark
    # one; either may be blank and the other stands in.
    image_light = Column(UnicodeText, default='', server_default='')
    image_dark = Column(UnicodeText, default='', server_default='')

    # Nobody pumps this one: an egg white, a sprig of mint, or a bottle that
    # is on the bar but not plumbed in. The mixer skips it and never counts it
    # against a drink's availability, while character still says what it tastes
    # like, so the amounts a person is asked for stay right.
    external = Column(Boolean, default=False, server_default='0')

    # What this sits under. Any ingredient may hold others, so "Citrus Vodka"
    # is just an ingredient that happens to have bottles filed beneath it --
    # nameable in a recipe, and pourable in its own right if that is really
    # what is loaded. Nesting goes as deep as it needs: Eagle Rare under
    # Bourbon under Whiskey all resolve. No foreign key, as on every machine;
    # `Ingredient.children` states its join instead.
    parent_id = Column(Integer, nullable=True)
    # Preference order among siblings; lowest is reached for first.
    substitute_rank = Column(Integer, default=0, server_default='0')
    # Cleared for a bottle that should never stand in for its category.
    can_substitute = Column(Boolean, default=True, server_default='1')

    # Kept off the shots list by hand. The list already drops what has no
    # alcohol in it and what the shelf files as bitters, which covers most of
    # the machine -- this is for the rest: the syrup that happens to be 20%,
    # the liqueur that belongs in a drink and nowhere near a glass on its own.
    # Somebody standing behind the bar knows which those are and there is no
    # rule that will work it out for them, so this is a switch rather than an
    # inference.
    exclude_from_shots = Column(Boolean, nullable=False, default=False, server_default='0')

    # --- what the bottle costs ----------------------------------------------
    #
    # Two numbers describing the bottle standing on the machine right now.
    # Dividing one by the other gives a price per millilitre, and every pour
    # writes down what it cost at the moment it happened.
    #
    # It answers the question that made this worth having -- the same bottle
    # bought again at a different price. Loading the new one means putting the
    # new price here, which changes what future pours are charged and leaves
    # what has already been poured recorded at what it actually cost.
    #
    # This said "deliberately not an inventory system: no stock level, no
    # depletion, those are a different program". True of two floats on an
    # ingredient, and no longer true of the machine: a container is the vessel
    # on a pump, it knows what it holds, a refill says it is full, and every
    # pour records which pump served it -- so what is left is arithmetic. See
    # bartendro/levels.py.
    #
    # These two stay what they are, though, and are not that. The figures here
    # describe the *kind of thing*, which is what a fresh vessel is stamped
    # from when somebody taps it onto a pump; how much is in a particular jug
    # is the jug's business. There is still no purchase ledger, and nothing
    # here counts down.

    #: What a full bottle of it holds. 0 means nobody has said.
    bottle_ml = Column(Float, nullable=False, default=0, server_default='0')
    #: What that bottle cost, in whatever currency the bar is counting in --
    #: there is one bar and it buys in one place. 0 means nobody has said.
    bottle_cost = Column(Float, nullable=False, default=0, server_default='0')
    #: When that price was last set, so the ingredient list can say how stale
    #: it is. 0 for never.
    bottle_priced_at = Column(Integer, nullable=False, default=0, server_default='0')

    query = db.session.query_property()

    def __init__(self, name='', brand='', desc='', abv=0, character=0,
                 type=TYPE_UNKNOWN, data=None):
        if data:
            self.update(data)
            return
        self.name = name
        self.brand = brand
        self.desc = desc
        self.abv = abv
        self.character = character
        self.type = type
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
        if 'type' in data:
            self.type = int(data['type'])
        if 'external' in data:
            self.external = bool(data['external'])
        # Nothing perches a lime wheel on a glass through a length of tubing.
        # Held on the row rather than checked wherever it matters, so what is
        # stored is true on its own.
        if self.type == TYPE_GARNISH:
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
