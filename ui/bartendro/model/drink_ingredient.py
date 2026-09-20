# -*- coding: utf-8 -*-
from bartendro import db
from bartendro.model import units
from sqlalchemy import Column, Integer, Float, ForeignKey, Index


class DrinkIngredient(db.Model):
    """One line of a recipe: an ingredient, an amount, and where it belongs.

    The amount is a number plus a unit -- 2 parts, 1.5 oz, 2 dashes -- and the
    optional step says which instruction consumes it. A line with no step
    belongs to the drink's implicit dispensing step, which is how every recipe
    written before instructions existed behaves.
    """

    __tablename__ = 'drink_ingredient'
    id = Column(Integer, primary_key=True)
    drink_id = Column(Integer, ForeignKey('drink.id'), nullable=False)
    ingredient_id = Column(Integer, ForeignKey('ingredient.id'), nullable=False)
    value = Column(Float, default=1)
    unit = Column(Integer, default=units.UNIT_PARTS)
    step_id = Column(Integer, ForeignKey('drink_step.id'), nullable=True)
    # Set when this must never be pumped even though it could be. Garnishes and
    # dashes are excluded by their unit and do not need the flag.
    manual = Column(Integer, default=0)

    query = db.session.query_property()

    def __init__(self, drink=None, ingredient=None, value=1,
                 unit=units.UNIT_PARTS, step=None, manual=False):
        if drink is not None:
            self.drink = drink
            self.drink_id = drink.id
        if ingredient is not None:
            self.ingredient = ingredient
            self.ingredient_id = ingredient.id
        self.value = value
        self.unit = unit
        self.manual = int(bool(manual))
        if step is not None:
            self.step = step
            self.step_id = step.id

    @property
    def is_dispensable(self):
        """Could the hardware deliver this at all, plumbing aside?

        False for garnishes and dashes, which are below the pump's resolution,
        and for anything explicitly marked manual.
        """
        return units.is_dispensable(self.unit) and not self.manual

    @property
    def is_garnish(self):
        """Whether this line is decoration rather than drink.

        See TYPE_GARNISH: contributes nothing to the drink but the look and
        smell of it. So it has no volume in any unit -- answering one is how a
        cherry came to be offered to a guest as four millilitres.
        """
        from bartendro.model.ingredient import TYPE_GARNISH

        return (self.ingredient.type or 0) == TYPE_GARNISH

    @property
    def shares_the_parts(self):
        """Whether this line takes a share of what the pumps build.

        Parts are a ratio between the liquids the machine puts in the glass.
        Something that is never going through a pump is not one of them, and a
        share spent on it is a share the pumps do not pour: an egg white
        written as one part of a twenty-nine part whiskey sour took four of the
        drink's hundred and twenty millilitres, so the machine built a hundred
        and sixteen and the card asked for "4 ml Egg White".

        Never-pumped is the ingredient's own `external` -- on the bar but not
        plumbed in -- rather than anything about tonight's plumbing, so a
        recipe's proportions do not shift when somebody loads a bottle.

        `manual` is deliberately not here. That is a measured liquid a person
        pours because this recipe says so, and it is still part of the ratio.

        An absolute amount is unaffected either way: "30 ml cream" is a real
        volume whoever pours it, and still takes its room out of the serving
        size so the drink comes out the size it claims.
        """
        return not self.is_garnish and not self.ingredient.external

    def volume_ml(self, total_ml=None, total_parts=None):
        """Absolute volume for this line, or None where it has none.

        Absolute units answer on their own. Parts need the drink's total volume
        and the sum of its parts, since a part means nothing by itself -- and a
        line that took no share of those parts cannot be given a slice of them,
        so it answers nothing and the amount is left to the person adding it.
        """
        if self.is_garnish:
            return None
        absolute = units.to_ml(self.value, self.unit)
        if absolute is not None:
            return absolute
        if (self.unit == units.UNIT_PARTS and self.shares_the_parts
                and total_ml and total_parts):
            return total_ml * (float(self.value) / total_parts)
        return None

    def json(self):
        return {
            'id': self.id,
            'ingredient_id': self.ingredient_id,
            'value': self.value,
            'unit': self.unit,
            'step_id': self.step_id,
            'manual': bool(self.manual),
            'dispensable': self.is_dispensable,
        }

    def __repr__(self):
        return "<DrinkIngredient(%s, drink=%s, ingredient=%s, %s)>" % (
            self.id or -1,
            self.drink_id,
            self.ingredient_id,
            units.format_amount(self.value, self.unit),
        )


# Recipe lines are always fetched a drink at a time.
Index('drink_ingredient_drink_ndx', DrinkIngredient.drink_id)
