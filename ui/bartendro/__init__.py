#!/usr/bin/env python

import os
from flask import Flask, request, render_template
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from sqlalchemy.orm import relationship, backref

SQLALCHEMY_DATABASE_FILE = 'bartendro.db'
# Overridable so a test run, or a second instance, can be pointed somewhere
# disposable. Without this the only database reachable from an import is the
# one the robot is pouring from, and anything that creates or drops tables
# does it there.
SQLALCHEMY_DATABASE_URI = os.environ.get(
    'BARTENDRO_DATABASE_URI', 'sqlite:///../' + SQLALCHEMY_DATABASE_FILE)
SECRET_KEY = 'let our bot get you drunk!'

STATIC_PATH = "/static"
STATIC_FOLDER = "content/static"
TEMPLATE_FOLDER = "content/templates"

app = Flask(__name__,
            static_url_path=STATIC_PATH,
            static_folder=os.path.join("..", STATIC_FOLDER),
            template_folder=os.path.join("..", TEMPLATE_FOLDER))
app.config.from_object(__name__)
db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.login_view = "/admin/login"
login_manager.setup_app(app)

# Import models
from bartendro.model.drink import Drink
from bartendro.model.custom_drink import CustomDrink
from bartendro.model.drink_name import DrinkName
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.drink_step import DrinkStep

from bartendro.model.ingredient import Ingredient
from bartendro.model.ingredient_group import IngredientGroup
from bartendro.model.ingredient_group_member import IngredientGroupMember

from bartendro.model.dispenser import Dispenser
from bartendro.model.drink_log import DrinkLog
from bartendro.model.shot_log import ShotLog
from bartendro.model.version import DatabaseVersion
from bartendro.model.option import Option

Drink.name = relationship(DrinkName, backref=backref("drink"))

Drink.ingredients = relationship(DrinkIngredient, backref=backref("drink"))
Drink.steps = relationship(DrinkStep, backref=backref("drink"),
                           order_by=DrinkStep.seq)
DrinkIngredient.step = relationship(DrinkStep, backref=backref("ingredients"))
DrinkIngredient.ingredient = relationship(Ingredient, backref=backref("drink_ingredient"))

# This is the proper relationship from above.
#DrinkIngredient.drink= relationship(Drink, backref=backref("drink_ingredient"))

Dispenser.ingredient = relationship(Ingredient, backref=backref("dispenser"))
IngredientGroup.abstract_ingredient = relationship(Ingredient, backref=backref("heads_groups"))

# A category and the ingredients filed under it. Self-referential, so the tree
# can be any depth: Eagle Rare under Bourbon under Whiskey.
Ingredient.children = relationship(
    Ingredient,
    backref=backref("parent", remote_side=[Ingredient.id]),
    foreign_keys=[Ingredient.parent_id],
)
IngredientGroupMember.ingredient_group = relationship(IngredientGroup, backref=backref("members"))
IngredientGroupMember.ingredient = relationship(Ingredient, backref=backref("group_memberships"))
CustomDrink.drink = relationship(Drink, backref=backref("custom_drink"))

DrinkLog.drink = relationship(Drink)
ShotLog.ingredient = relationship(Ingredient)

# Import views
from bartendro.view import root, trending
from bartendro.view.admin import ingredient as ingredient_admin, drink as drink_admin, \
                                 dispenser as admin_dispenser, report, liquidlevel, user, options, debug
from bartendro.view.drink import drink
from bartendro.view.ws import ingredient as ws_ingredient, dispenser as ws_dispenser, drink as ws_drink, \
                              misc as ws_misc, liquidlevel, option as ws_options, \
                              network as ws_network

@app.before_request
def before_request(exception=None):
    if not app.startup_err or request.path.startswith("/static"):
        return
    return render_template("startup_error", startup_err = app.startup_err)
