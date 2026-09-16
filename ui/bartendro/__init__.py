#!/usr/bin/env python

import os
from flask import Flask, jsonify, request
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


STATIC_PATH = "/static"
STATIC_FOLDER = "content/static"
TEMPLATE_FOLDER = "content/templates"

app = Flask(__name__,
            static_url_path=STATIC_PATH,
            static_folder=os.path.join("..", STATIC_FOLDER),
            template_folder=os.path.join("..", TEMPLATE_FOLDER))
app.config.from_object(__name__)

# Per machine, made on first boot and kept in the instance directory. This was
# a constant in this file, shared by every Bartendro ever built -- and the
# session cookie it signs is the whole of the authentication check, so anyone
# with the repo could mint one. See bartendro/secrets_file.py.
from bartendro import secrets_file  # noqa: E402
app.config['SECRET_KEY'] = secrets_file.load_or_create(app.instance_path)

db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.login_view = "/admin/login"
login_manager.setup_app(app)

# Import models
from bartendro.model.drink import Drink
from bartendro.model.custom_drink import CustomDrink
from bartendro.model.drink_name import DrinkName
from bartendro.model.drink_style import DrinkStyle
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.drink_step import DrinkStep

from bartendro.model.ingredient import Ingredient
from bartendro.model.ingredient_component import IngredientComponent

from bartendro.model.dispenser import Dispenser
from bartendro.model.version import DatabaseVersion
from bartendro.model.option import Option

# Who drank what, and out of which glass.
from bartendro.model.glass import Glass
from bartendro.model.glass_type import GlassType
from bartendro.model.container import Container, Refill
from bartendro.model.tag import Tag
from bartendro.model.user import User
from bartendro.model.pour import Pour, PourIngredient

# Which screens the bar has been introduced to. Nothing to do with who is
# standing at them; see bartendro/pairing.py.
from bartendro.model.device import Device, PairingCode

Drink.name = relationship(DrinkName, backref=backref("drink"))
Drink.style = relationship(DrinkStyle, backref=backref("drinks"))

Drink.ingredients = relationship(DrinkIngredient, backref=backref("drink"))
Drink.steps = relationship(DrinkStep, backref=backref("drink"),
                           order_by=DrinkStep.seq)
DrinkIngredient.step = relationship(DrinkStep, backref=backref("ingredients"))
DrinkIngredient.ingredient = relationship(Ingredient, backref=backref("drink_ingredient"))

# This is the proper relationship from above.
#DrinkIngredient.drink= relationship(Drink, backref=backref("drink_ingredient"))

Dispenser.ingredient = relationship(Ingredient, backref=backref("dispenser"))

# The vessel standing on a pump, and what it holds. Neither is read by the pour
# path -- `Dispenser.ingredient_id` above is still what pours -- so these are
# for the screens that stock the machine and for the refill arithmetic.
Dispenser.container = relationship(Container, backref=backref("dispenser",
                                                              uselist=False))
Container.ingredient = relationship(Ingredient)
Refill.container = relationship(Container, backref=backref("refills"))

# What an ingredient is made of, when it is made rather than poured. Ordered,
# because a recipe for it reads in an order even though the pour does not care.
Ingredient.components = relationship(
    IngredientComponent,
    primaryjoin=Ingredient.id == IngredientComponent.ingredient_id,
    order_by=IngredientComponent.sequence,
    backref=backref("made_into"),
)
IngredientComponent.component = relationship(
    Ingredient, primaryjoin=Ingredient.id == IngredientComponent.component_id)

# A category and the ingredients filed under it. Self-referential, so the tree
# can be any depth: Eagle Rare under Bourbon under Whiskey.
Ingredient.children = relationship(
    Ingredient,
    backref=backref("parent", remote_side=[Ingredient.id]),
    foreign_keys=[Ingredient.parent_id],
)
# The tag in a glass's base, and the bands somebody has been given. One tag
# table so a uid means one thing; see model/tag.py.
#
# Deleted with what they belong to, rather than left behind: a tag pointing at
# neither a glass nor a person is exactly what the check constraint forbids,
# and a uid still claimed by nothing would block the next glass that wanted it.
Glass.tag = relationship(Tag, backref=backref("glass"), uselist=False,
                         cascade="all, delete-orphan")
User.bands = relationship(Tag, backref=backref("wearer"),
                          primaryjoin="User.id == Tag.user_id",
                          cascade="all, delete-orphan")
Container.tag = relationship(Tag, backref=backref("container"), uselist=False,
                             cascade="all, delete-orphan")

# The shape a glass is. Only a default for its capacity and a way to count
# the shelf by shape -- nothing at pour time reads it.
Glass.type = relationship(GlassType, backref=backref("glasses"))
CustomDrink.drink = relationship(Drink, backref=backref("custom_drink"))

# A pour keeps the drink's name of its own, so this is for reading forward
# from a recipe, not for finding out what a pour was called.
Pour.drink = relationship(Drink)
Pour.glass = relationship(Glass)
Glass.user = relationship(User)
Pour.user = relationship(User)
Pour.ingredients = relationship(PourIngredient, backref=backref("pour"),
                                cascade="all, delete-orphan")
PourIngredient.ingredient = relationship(Ingredient)

# Import views
# The API, which is all there is. There was a whole second UI here in Jinja --
# a drinks page, a shots page, an admin section -- reachable only by hitting
# Flask directly, since Caddy serves the React bundle for everything it does
# not proxy. It outlived its usefulness the moment logging in stopped needing
# an HTML form, and until it went, `dev.sh` put a convincing but dead copy of
# the machine on port 8080 next to the real one on 5173.
from bartendro.auth import load_user, unauthorized  # noqa: F401 -- registers both
from bartendro.view.ws import ingredient as ws_ingredient, dispenser as ws_dispenser, drink as ws_drink, \
                              misc as ws_misc, liquidlevel, option as ws_options, \
                              network as ws_network, report as ws_report, \
                              user as ws_user, glass as ws_glass, \
                              pours as ws_pours, bac as ws_bac, \
                              setup as ws_setup, device as ws_device, \
                              container as ws_container


@app.after_request
def dont_guess_the_type(response):
    """Take the machine at its word about what it is serving.

    Everything under /static/images is a file somebody uploaded, and the one
    thing standing between an uploaded file and a script running on this origin
    is the content type it is served with. Sniffing is a browser deciding that
    the type looks wrong and having a guess instead, which is exactly the
    decision that must not be available here.

    Set on every response rather than on the uploads alone: it costs one header
    and there is nothing this machine serves that anybody should be guessing
    about. Here rather than in the Caddyfile because the dev server has no
    Caddy in front of it, and a protection only the robot gets is one nobody
    tests.
    """
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    return response


@app.before_request
def before_request(exception=None):
    """Refuse everything while the machine has not come up.

    JSON, because every caller left is the API. This used to answer with an
    HTML page, which /ws/status -- the one endpoint whose whole job is to
    report a startup failure -- could then never get past.
    """
    if not app.startup_err or request.path.startswith("/static"):
        return
    return jsonify(state="error", ok=False, busy=False,
                   message=app.startup_err, dispensers=0), 503
