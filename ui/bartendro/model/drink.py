# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, UnicodeText, ForeignKey
from sqlalchemy.types import TypeDecorator
from bartendro.model.drink_name import DrinkName
from operator import attrgetter

# Last-resort default only. The serving size a drink actually pours comes from
# its own sugg_size, falling back to the drink_size option -- see _drink_json.
DEFAULT_SUGGESTED_DRINK_SIZE = 120  # ml


class IntegerFlag(TypeDecorator):
    """A yes/no that the 2013 schema stores as INTEGER.

    Boolean would read the same and declare BOOLEAN, which puts a database
    built from the models on a different schema from every machine -- one of
    the drifts test_models_match_the_migration exists to catch.
    """

    impl = Integer
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else int(bool(value))

    def process_result_value(self, value, dialect):
        return None if value is None else bool(value)


class Drink(db.Model):
    """
    Defintion of a drink. Pretty bare since name is in drink_name and drink details are in drink_liquid
    """

    __tablename__ = 'drink'
    id = Column(Integer, primary_key=True)
    desc = Column(UnicodeText, nullable=False)
    name_id = Column(Integer, ForeignKey('drink_name.id'), nullable=False)
    sugg_size = Column(Integer, nullable=False, server_default='118')
    # The menu section this belongs to, and where it sits within it. No
    # foreign key, as on every machine: the column arrived in a table rebuild
    # that carried none, and `Drink.style` states its join instead.
    style_id = Column(Integer, nullable=True)
    sort_order = Column(Integer, default=0, server_default='0')
    image_light = Column(UnicodeText, default='', server_default='')
    image_dark = Column(UnicodeText, default='', server_default='')
    popular = Column(IntegerFlag, server_default='0')
    available = Column(IntegerFlag)
    # How many of this recipe's steps happen before the machine pours.
    #
    # A recipe is a procedure and the pour is one step in it. Everything above
    # this is preparation -- put a shaker under the spout, fill it with ice,
    # add the egg white -- and everything below it is finishing.
    #
    # A count rather than a pointer at the step it follows: a count cannot
    # dangle when a step is deleted, and the recipe editor already moves steps
    # and fixes up ingredient references by position, so a count is the same
    # currency it already deals in.
    #
    # 0 means the machine pours first, which is what every recipe did before
    # this column existed and is what they all still say.
    steps_before_pour = Column(Integer, nullable=False, default=0,
                               server_default='0')

    # Not for storing in the DB, but for telling the UI if a drink is lucky
    am_lucky = 0

    query = db.session.query_property()

    def __init__(self, desc='', data=None, size=DEFAULT_SUGGESTED_DRINK_SIZE, popular=False, available=True):
        self.name = DrinkName()
        if data:
            self.update(data)
            return
        self.desc = desc
        self.size = size
        self.popular = popular
        self.available = available
        self.sugg_size = 0
        db.session.add(self)

    def set_ingredients_text(self, txt=""):
        self.display_ingredients = [{'name': txt,
                             'id': 0,
                             'parts': 1,
                             'character': 0
                             }]

    def process_ingredients(self):
        """Flatten the ingredient rows into display dicts for the templates.

        Kept separate from the `ingredients` relationship: assigning the dicts
        over the relationship would detach it from the session.
        """
        rows = sorted(self.ingredients,
                      key=attrgetter('ingredient.abv', 'ingredient.name'),
                      reverse=True)
        self.display_ingredients = [{'name': r.ingredient.name,
                                     'id': r.ingredient.id,
                                     'parts': r.value,
                                     'unit': r.unit,
                                     'manual': bool(r.manual),
                                     'character': r.ingredient.character,
                                     } for r in rows]

    def set_lucky(self, lucky):
        self.am_lucky = lucky

    def __repr__(self):
        return "<Drink>(%d,%s,%s,%s)>" % (self.id or -1, self.name.name, self.desc, " ".join(["<DrinkIngredient>(%d)" % (r.id or -1) for r in self.ingredients]))
