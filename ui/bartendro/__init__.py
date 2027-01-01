#!/usr/bin/env python

import os
from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException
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

app = Flask(__name__,
            static_url_path=STATIC_PATH,
            static_folder=os.path.join("..", STATIC_FOLDER))
app.config.from_object(__name__)

# Per machine, made on first boot and kept in the instance directory. This was
# a constant in this file, shared by every Bartendro ever built -- and the
# session cookie it signs is the whole of the authentication check, so anyone
# with the repo could mint one. See bartendro/secrets_file.py.
from bartendro import secrets_file  # noqa: E402
app.config['SECRET_KEY'] = secrets_file.load_or_create(app.instance_path)

# Counts writes, so every screen can tell that one happened. Imported up here
# with the rest of the plain modules: it knows nothing about the app, the
# database or a request, which is what lets the response hook at the bottom of
# this file call it without an import cycle.
from bartendro import changes  # noqa: E402

# The login cookie, which is the whole of the authorisation check: whoever
# holds it is whoever it says. The device and setup-claim cookies are set by
# hand and already say this; this one is minted by Flask from the config, which
# is why it was the one left saying nothing.
#
# Lax means it is not sent on a request another site made -- so a page in a
# guest's browser cannot post to the machine as the bartender logged in at the
# tablet. It is still sent when somebody follows a link here, which is what
# keeps a bookmark working, and is why anything that acts on a GET is a hole
# this does not close.
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
# Deliberately not SESSION_COOKIE_SECURE. The machine serves plain http on
# purpose -- scripts/Caddyfile disables the https redirect, because a browser
# that has not been taught to trust this machine's own authority meets a
# full-page warning, and that would be the first thing every guest saw. Secure
# would mean the cookie was never set over http, so nobody could log in on the
# half of the machine most people reach. https is what Web NFC needs and what
# the bar's own screens use; it is not what the machine can insist on.
#
# HttpOnly is Flask's default and is left to it.


from flask.sessions import SecureCookieSessionInterface  # noqa: E402
from bartendro import samesite  # noqa: E402


class _SessionCookie(SecureCookieSessionInterface):
    """The login cookie, Lax except to the one browser that cannot use it.

    Asked per request rather than read once from the config, because the
    answer depends on who is asking -- see samesite.py. An after_request hook
    cannot do this: Flask writes the session cookie after every one of those
    has run.
    """

    def get_cookie_samesite(self, app):
        return samesite.samesite()


app.session_interface = _SessionCookie()

db = SQLAlchemy(app)

login_manager = LoginManager()
# No login_view. It named "/admin/login", a URL that has not existed for some
# time -- and it would not be used if it did: `auth.unauthorized` is registered
# as the handler and raises 401 rather than redirecting anywhere, because
# logging in is POST /ws/session and the frontend looks for the status code.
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
from bartendro.model.version import DatabaseVersion  # noqa: F401 -- registers the model
from bartendro.model.option import Option  # noqa: F401 -- registers the model

# Who drank what, and out of which vessel.
from bartendro.model.vessel import Vessel
from bartendro.model.vessel_type import VesselType
from bartendro.model.refill import Refill
from bartendro.model.tag import Tag
from bartendro.model.user import User
from bartendro.model.pour import Pour, PourIngredient

# Which screens the bar has been introduced to. Nothing to do with who is
# standing at them; see bartendro/pairing.py.
from bartendro.model.device import Device, PairingCode  # noqa: F401 -- registers the models

Drink.name = relationship(DrinkName, backref=backref("drink"))
# style_id, type_id and parent_id carry no foreign key on any machine, so these
# three say how they join rather than leaving the ORM to find one.
Drink.style = relationship(DrinkStyle, backref=backref("drinks"),
                           primaryjoin=DrinkStyle.id == Drink.style_id,
                           foreign_keys=[Drink.style_id])

# In the order the recipe was written, which is the order it is read in -- on
# the card, on the drink page, and in the editor somebody dragged them into.
# `_apply_recipe` deletes every line and writes them back in the order it was
# sent, so the ids ascend in that order and sorting by them is sorting by the
# recipe. Said out loud because without it this was whatever SQLite happened to
# return, which is the same answer for a different reason and only until it
# is not.
Drink.ingredients = relationship(DrinkIngredient, backref=backref("drink"),
                                 order_by=DrinkIngredient.id)
Drink.steps = relationship(DrinkStep, backref=backref("drink"),
                           order_by=DrinkStep.seq)
DrinkIngredient.step = relationship(DrinkStep, backref=backref("ingredients"))
DrinkIngredient.ingredient = relationship(Ingredient, backref=backref("drink_ingredient"))

# This is the proper relationship from above.
#DrinkIngredient.drink= relationship(Drink, backref=backref("drink_ingredient"))

Dispenser.ingredient = relationship(Ingredient, backref=backref("dispenser"))

# The vessel standing on a pump, and what it holds. Neither is read by the pour
# path -- `Dispenser.ingredient_id` above is still what pours -- so these are
# for the screens that stock the machine and for the fill arithmetic.
#
# One table for both, because a tagged vessel is a tagged vessel whether
# somebody drinks out of it or a tube goes into it. This relationship is also
# what says a vessel is on a pump at all: the role is derived from here.
Dispenser.vessel = relationship(Vessel, backref=backref("dispenser",
                                                        uselist=False))
Vessel.ingredient = relationship(Ingredient)
Refill.vessel = relationship(Vessel, backref=backref("refills"))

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
    primaryjoin=Ingredient.id == Ingredient.parent_id,
    foreign_keys=[Ingredient.parent_id],
)
# The tag on a vessel, and the bands somebody has been given. One tag table so
# a uid means one thing; see model/tag.py.
#
# Deleted with what they belong to, rather than left behind: a tag pointing at
# neither a vessel nor a person is exactly what the check constraint forbids,
# and a uid still claimed by nothing would block the next vessel that wanted it.
Vessel.tag = relationship(Tag, backref=backref("vessel"), uselist=False,
                          cascade="all, delete-orphan")
User.bands = relationship(Tag, backref=backref("wearer"),
                          primaryjoin="User.id == Tag.user_id",
                          cascade="all, delete-orphan")
# The shape a vessel is. Only a default for its capacity and its thresholds,
# and a way to count the shelf by shape -- nothing at pour time reads it.
Vessel.type = relationship(VesselType, backref=backref("vessels"),
                           primaryjoin=VesselType.id == Vessel.type_id,
                           foreign_keys=[Vessel.type_id])
CustomDrink.drink = relationship(Drink, backref=backref("custom_drink"))

# A pour keeps the drink's name of its own, so this is for reading forward
# from a recipe, not for finding out what a pour was called.
Pour.drink = relationship(Drink)
Pour.vessel = relationship(Vessel)
Vessel.user = relationship(User)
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
# Imported for the routes they register, and for nothing else.
from bartendro.view.ws import (  # noqa: F401
    ingredient as ws_ingredient, dispenser as ws_dispenser, drink as ws_drink,
    misc as ws_misc, liquidlevel, option as ws_options,
    network as ws_network, report as ws_report,
    user as ws_user, vessel as ws_vessel,
    pours as ws_pours, bac as ws_bac,
    setup as ws_setup, device as ws_device,
    pump as ws_pump, email as ws_email, advisor as ws_advisor)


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

    version = request.args.get('v', '')
    if (request.endpoint == 'static' and response.status_code in (200, 304)
            and request.path.startswith(('/static/images/cards/', '/static/images/drinks/',
                                         '/static/images/ingredients/'))
            and len(version) == 8 and all(c in '0123456789abcdef' for c in version)):
        response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'

    # And nothing under /ws is worth keeping. These answer questions about
    # what is standing on the machine right now -- what is in each bottle, how
    # full it is, who is logged in -- and every one of them is wrong the moment
    # anybody touches the bar.
    #
    # None of them carry a Last-Modified or an ETag, so a browser has nothing
    # to revalidate against and is left to guess how long an answer is good
    # for. Guessing wrong looks exactly like a screen that has stopped working:
    # the write goes through, the toast says so, and the row above it goes on
    # showing what it showed before until somebody reloads the page -- a reload
    # being the one thing that forces the cache to be skipped.
    #
    # setdefault, so the scan stream keeps the no-cache it sets for itself.
    if request.path.startswith('/ws/'):
        response.headers.setdefault('Cache-Control', 'no-store')
    return response


#: Methods that can have changed something. A GET that changes anything is a
#: bug -- see READS in tests/test_verbs.py, which is the allowlist enforcing
#: exactly that -- so this can be read as "everything that writes".
WRITING_METHODS = ('POST', 'PUT', 'PATCH', 'DELETE')


@app.after_request
def say_that_something_changed(response):
    """Move the revision on, for every screen that is not this one.

    Here rather than in the endpoints because there are a hundred and forty of
    them and this must not depend on each one remembering. Every write to the
    machine comes through this hook whatever it touched, so a setting added
    next year propagates without anybody thinking about it -- which is the
    whole point, and the reason this is not a topic per kind of thing.

    Successful writes only. A refusal changed nothing, and telling five screens
    to re-read because somebody typed a bad password is noise.
    """
    if (request.method in WRITING_METHODS
            and request.path.startswith('/ws/')
            and request.endpoint != 'record_interest'
            and response.status_code < 400):
        changes.bump()
    return response


@app.errorhandler(HTTPException)
def ws_refusals_are_json(err):
    """Answer the API in the API's language.

    Everything under /ws is talked to by fetch and read as JSON, but a refusal
    came back as werkzeug's HTML error page -- a title, a heading and the
    sentence, in that order. The browser had nothing to do with that but strip
    the tags, which glues the three together and leaves the entities behind, so
    a bar that could not pour was told:

        500 Internal Server Error Internal Server Error &#39;Bartendro is
        unable to pour drinks right now. Sorry.&#39;

    The quotes were `error.py` and are fixed there. This is the rest of it: the
    sentence on its own, in a shape the caller already knows how to read.

    Only under /ws. Anything else is a person with a browser, and werkzeug's
    page is the right answer for them.

    `str()` on the description because the endpoints hand these exceptions
    rather than strings -- `raise InternalServerError(err)` -- and jsonify has
    no idea what to do with one.
    """
    if not request.path.startswith('/ws/'):
        return err
    return jsonify(message=str(err.description), code=err.code), err.code


# The fallback driver lets the UI operate but must never record a simulated
# pour as a real one. Explicit simulation has no startup error.
_BOARD_COMMANDS = {
    "ws_drink_pour", "ws_shots", "ws_dispenser_on", "ws_dispenser_reverse",
    "ws_dispenser_off", "ws_dispenser_ticks", "ws_dispenser_test",
    "ws_dispenser_clean", "ws_dispenser_clean_left", "ws_dispenser_clean_right",
    "ws_dispensers_leds", "ws_dispenser_point", "ws_liquidlevel_test",
    "ws_test_chain", "ws_check_levels", "ws_reset",
}


@app.before_request
def require_board_for_commands():
    if request.endpoint in _BOARD_COMMANDS and getattr(app, "startup_err", ""):
        return jsonify(state="error", ok=False, busy=False,
                       message=app.startup_err, dispensers=0), 503
