# -*- coding: utf-8 -*-
import os
import json
import logging
from werkzeug.exceptions import ServiceUnavailable, InternalServerError
from bartendro import app, db, fsm, STATIC_FOLDER
from flask import Flask, request, Response
from flask_login import login_required, current_user
from bartendro.model.drink import Drink
from bartendro.model.ingredient import Ingredient
from bartendro.form.ingredient import IngredientForm
from bartendro.error import BartendroBusyError, BartendroBrokenError, BartendroCantPourError, BartendroCurrentSenseError
import codecs

log = logging.getLogger('bartendro')

@app.route('/ws/reset')
@login_required
def ws_reset():
    driver = app.driver
    mc = app.mc
    mc.delete("top_drinks")
    mc.delete("other_drinks")
    mc.delete("available_drink_list")
    driver.reset()
    app.mixer.reset()
    return "ok\n"

@app.route('/ws/test')
@login_required
def ws_test_chain():
    driver = app.driver
    for disp in range(driver.count()):
        if not driver.ping(disp):
            log.error("Dispense %d failed ping" % (disp + 1))
            return "Dispenser %d failed ping." % (disp + 1)

    return ""

@app.route('/ws/checklevels')
@login_required
def ws_check_levels():
    mixer = app.mixer
    try:
        mixer.check_levels()
    except BartendroCantPourError as err:
        raise BadRequest(err)
    except BartendroBrokenError as err:
        raise InternalServerError(err)
    except BartendroBusyError as err:
        raise ServiceUnavailable(err)

    return ""

@app.route('/ws/download/bartendro.db')
@login_required
def ws_download_db():

    # close the connection to the database to flush anything that might still be in a cache somewhere
    db.session.bind.dispose()

    # Now read the database into memory
    try:
        with codecs.open("bartendro.db", "r", encoding='utf-8') as fh:
            db_data = fh.read()

    except IOError as e:
        raise ServiceUnavailable("Error: downloading database failed: %s" % e)

    r = Response(db_data, mimetype='application/x-sqlite')
    r.set_cookie("fileDownload", "true")
    return r


STATE_NAMES = {
    fsm.STATE_START: "starting",
    fsm.STATE_CHECK: "checking",
    fsm.STATE_READY: "ready",
    fsm.STATE_LOW: "low",
    fsm.STATE_OUT: "out",
    fsm.STATE_HARD_OUT: "out",
    fsm.STATE_PRE_POUR: "pouring",
    fsm.STATE_POURING: "pouring",
    fsm.STATE_POUR_DONE: "ready",
    fsm.STATE_CURRENT_SENSE: "error",
    fsm.STATE_ERROR: "error",
    fsm.STATE_TEST_DISPENSE: "pouring",
}

# What a person should do about each state, in their words.
STATE_MESSAGES = {
    "starting": "Warming up.",
    "checking": "Checking liquid levels.",
    "ready": "Ready to pour.",
    "low": "Running low on something.",
    "out": "Out of something. Check the dispensers.",
    "pouring": "Pouring a drink.",
    "error": "Something went wrong. Bartendro needs attention.",
}


@app.route('/ws/status')
def ws_status():
    """Whether the machine can pour right now, and why not if it cannot.

    Public and cheap: the UI polls this, and a customer staring at a screen
    that says nothing is worse than one that says the bot is in trouble.
    """
    startup_err = getattr(app, 'startup_err', '')
    if startup_err:
        return json.dumps({
            'state': 'error',
            'ok': False,
            'busy': False,
            'message': startup_err,
            'dispensers': 0,
            'software_only': bool(getattr(app, 'software_only', 0)),
        }), 200, {'Content-Type': 'application/json'}

    try:
        raw = app.globals.get_state()
    except Exception:
        raw = fsm.STATE_ERROR

    state = STATE_NAMES.get(raw, "error")
    try:
        count = app.driver.count()
    except Exception:
        count = 0

    return json.dumps({
        'state': state,
        'ok': state not in ('error',),
        'busy': state == 'pouring',
        'message': STATE_MESSAGES.get(state, ''),
        'dispensers': count,
        'software_only': bool(getattr(app, 'software_only', 0)),
    }), 200, {'Content-Type': 'application/json'}


@app.route('/ws/session')
def ws_session():
    """Whether this browser is logged in.

    The UI used to answer this by requesting an admin endpoint and sniffing the
    content type of whatever came back, which silently mistook a JSON body
    served as text/html for a login page. An explicit endpoint that always
    answers 200 leaves nothing to infer.
    """
    return json.dumps({
        'authenticated': bool(current_user.is_authenticated),
        'user': getattr(current_user, 'username', '') or '',
    }), 200, {'Content-Type': 'application/json'}
