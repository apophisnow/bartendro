# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, UnicodeText, ForeignKey, Boolean
from bartendro.model.drink_name import DrinkName
from operator import attrgetter

# Last-resort default only. The serving size a drink actually pours comes from
# its own sugg_size, falling back to the drink_size option -- see _drink_json.
DEFAULT_SUGGESTED_DRINK_SIZE = 120  # ml


class Drink(db.Model):
    """
    Defintion of a drink. Pretty bare since name is in drink_name and drink details are in drink_liquid
    """

    __tablename__ = 'drink'
    id = Column(Integer, primary_key=True)
    desc = Column(UnicodeText, nullable=False)
    name_id = Column(Integer, ForeignKey('drink_name.id'), nullable=False)
    sugg_size = Column(Integer)
    # The menu section this belongs to, and where it sits within it.
    style_id = Column(Integer, ForeignKey('drink_style.id'), nullable=True)
    sort_order = Column(Integer, default=0)
    image_light = Column(UnicodeText, default='')
    image_dark = Column(UnicodeText, default='')
    popular = Column(Boolean)
    available = Column(Boolean)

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
