# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Float, ForeignKey, Index, Integer, UnicodeText


class Pour(db.Model):
    """One act of the machine pouring: a drink, a custom mix, or a shot.

    Replaces drink_log and shot_log, which were two tables for one event --
    shot_log existed only because changing the schema had been avoided, as its
    own docstring admitted.

    What is recorded here is the request: which recipe, how much was asked for,
    and who for. What actually left the bottles is in PourIngredient, because
    the two genuinely differ -- an ingredient can be substituted, and one line
    of a recipe can be split across several bottles.
    """

    __tablename__ = 'pour'
    id = Column(Integer, primary_key=True)
    time = Column(Integer, nullable=False, default=0, server_default='0')

    #: The recipe, where there was one. Null for a shot or a custom mix, and
    #: null again if the recipe is later deleted -- history is not a reason to
    #: keep a drink on the menu, and a deleted recipe used to leave log rows
    #: pointing at nothing, which quietly dropped them out of the breakdown
    #: while they still counted in the total.
    drink_id = Column(Integer, ForeignKey('drink.id', ondelete='SET NULL'))
    #: What it was called at the time. Kept because a recipe can be renamed or
    #: deleted, and "what did we pour on Saturday" should still answer.
    #:
    #: It is also what tells a drink from a shot: a pour made to a recipe has a
    #: name, a shot or a custom mix has none. The id cannot do that job -- it
    #: is cleared when a recipe is deleted, which would quietly reclassify
    #: every drink of it as a shot.
    drink_name = Column(UnicodeText, nullable=False, default='', server_default='')

    #: What was asked for. Not the sum of the lines below: a mix is split
    #: between its parts, and the drink is still one drink of that size.
    size_ml = Column(Integer, nullable=False, default=0, server_default='0')

    #: Which glass it went into, and whose it was at the time. Both null when
    #: nobody swiped -- an unattributed pour is a normal thing, not a gap.
    #:
    #: SET NULL for the same reason `drink_id` has it: the history stays and
    #: stops pointing at something that is gone. Declared rather than relied
    #: on -- SQLite honours it only under PRAGMA foreign_keys ON, which this
    #: database does not set -- so the delete endpoint does the clearing and
    #: this says what it is doing.
    vessel_id = Column(Integer, ForeignKey('vessel.id', ondelete='SET NULL'))
    user_id = Column(Integer, ForeignKey('user.id'))

    query = db.session.query_property()

    def __init__(self, time=0, drink_id=None, drink_name='', size_ml=0,
                 vessel_id=None, user_id=None):
        self.time = time
        self.drink_id = drink_id
        self.drink_name = drink_name
        self.size_ml = size_ml
        self.vessel_id = vessel_id
        self.user_id = user_id

    def __repr__(self):
        return "<Pour(%s,'%s',%sml)>" % (self.id or -1, self.drink_name, self.size_ml)


class PourIngredient(db.Model):
    """One ingredient that actually left a bottle, and how much of it.

    Written from the plan the pumps were given, after substitution and after a
    mix has been divided between its parts -- so this says Buffalo Trace when
    the Eagle Rare had run dry, which is what restocking needs to know.

    Recorded rather than derived. The report used to reconstruct this by
    joining the log to the recipe as it stands now, which meant editing a
    recipe rewrote last month's history, and which reported every drink
    ingredient as zero millilitres regardless.
    """

    __tablename__ = 'pour_ingredient'
    id = Column(Integer, primary_key=True)
    pour_id = Column(Integer, ForeignKey('pour.id'), nullable=False)
    ingredient_id = Column(Integer, ForeignKey('ingredient.id'), nullable=False)
    ml = Column(Float, nullable=False, default=0, server_default='0')

    # --- what was true at the time -------------------------------------------
    #
    # Both are copies of something the ingredient row still holds, and both are
    # copied for the same reason the drink's name is: the catalogue describes
    # the bottle on the machine now, and neither question here is about now.
    # A bar that re-brands a pump or buys the next bottle cheaper must not
    # thereby rewrite what Saturday cost or how strong Saturday's drinks were.
    #
    # Null, not zero, for a row written before this was recorded: unknown and
    # free are different answers, and so are unknown and alcohol-free. The
    # readers fall back to the ingredient as it stands, which is the best guess
    # available and is marked as a guess where it matters.

    #: Percent alcohol by volume as the catalogue had it when this poured.
    abv = Column(Float, nullable=True)
    #: What this much of it cost, at the price of the bottle that was loaded.
    cost = Column(Float, nullable=True)

    #: Which pump it came out of. Only the mixer knows: a bar can have two
    #: bottles of the same gin plumbed in and exactly one of them pours, chosen
    #: inside the pour lock from levels read a moment earlier. Nothing can work
    #: it out afterwards, which is why it is written down here.
    #:
    #: Null for an ingredient nobody pumped -- a garnish, an egg white -- and
    #: for every row written before this was recorded.
    dispenser_id = Column(Integer, ForeignKey('dispenser.id'), nullable=True)

    query = db.session.query_property()

    def __init__(self, pour_id=None, ingredient_id=None, ml=0, abv=None,
                 cost=None, dispenser_id=None):
        self.pour_id = pour_id
        self.ingredient_id = ingredient_id
        self.ml = ml
        self.abv = abv
        self.cost = cost
        self.dispenser_id = dispenser_id

    def __repr__(self):
        return "<PourIngredient(%s,%s,%sml)>" % (
            self.pour_id or -1, self.ingredient_id or -1, self.ml)


# Every report is a window of time, and everybody's own history is theirs.
Index('ix_pour_time', Pour.time)
Index('ix_pour_user', Pour.user_id)
Index('ix_pour_ingredient_pour', PourIngredient.pour_id)
