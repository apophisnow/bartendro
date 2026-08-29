# -*- coding: utf-8 -*-
import json
import logging
from time import sleep
from werkzeug.exceptions import ServiceUnavailable, InternalServerError
from bartendro import app, db, mixer
from flask import Flask, request
from flask_login import login_required, current_user
from bartendro.model.drink import Drink
from bartendro.model.ingredient import Ingredient
from bartendro.model.dispenser import Dispenser
from bartendro.form.ingredient import IngredientForm
from bartendro import fsm
from bartendro.error import BartendroBusyError, BartendroBrokenError, BartendroCantPourError, BartendroCurrentSenseError
from bartendro.router.driver import MOTOR_DIRECTION_FORWARD, MOTOR_DIRECTION_BACKWARD

log = logging.getLogger('bartendro')


@app.route('/ws/dispensers')
@login_required
def ws_dispensers_list():
    dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()
    result = []
    for d in dispensers:
        result.append({
            'id': d.id,
            'ingredient_id': d.ingredient_id,
            'ingredient_name': d.ingredient.name if d.ingredient else '',
            'level_reading': d.level_reading,
            'level_state': d.level_state,
        })
    return json.dumps(result), 200, {'Content-Type': 'application/json'}


@app.route('/ws/dispensers/save', methods=['POST'])
@login_required
def ws_dispensers_save():
    data = request.json
    for item in data:
        d = db.session.query(Dispenser).filter_by(id=item['id']).first()
        if d:
            d.ingredient_id = item['ingredient_id']
    db.session.commit()
    try:
        app.mc.delete("top_drinks")
        app.mc.delete("other_drinks")
        app.mc.delete("available_drink_list")
    except Exception:
        pass
    try:
        app.mixer.check_levels()
    except Exception:
        pass
    return json.dumps({"ok": True}), 200, {'Content-Type': 'application/json'}


@app.route('/ws/dispenser/<int:disp>/on')
def ws_dispenser_on(disp):
    if app.options.must_login_to_dispense and not current_user.is_authenticated():
        return "login required"

    return run_dispenser(disp, True)

@app.route('/ws/dispenser/<int:disp>/on/reverse')
def ws_dispenser_reverse(disp):
    if app.options.must_login_to_dispense and not current_user.is_authenticated():
        return "login required"

    return run_dispenser(disp, False)

def run_dispenser(disp, forward):
    if forward:
        app.driver.set_motor_direction(disp - 1, MOTOR_DIRECTION_FORWARD)
    else:
        app.driver.set_motor_direction(disp - 1, MOTOR_DIRECTION_BACKWARD)

    err = ""
    if not app.driver.start(disp - 1):
        err = "Failed to start dispenser %d" % disp
        log.error(err)

    return err

@app.route('/ws/dispenser/<int:disp>/off')
def ws_dispenser_off(disp):
    if app.options.must_login_to_dispense and not current_user.is_authenticated():
        return "login required"

    err = ""
    if not app.driver.stop(disp - 1):
        err = "Failed to stop dispenser %d" % disp
        log.error(err)

    app.driver.set_motor_direction(disp, MOTOR_DIRECTION_FORWARD) 
        
    return err

@app.route('/ws/dispenser/<int:disp>/test')
def ws_dispenser_test(disp):
    if app.options.must_login_to_dispense and not current_user.is_authenticated():
        return "login required"

    if app.globals.get_state() == fsm.STATE_ERROR:
        return "error state"

    dispenser = db.session.query(Dispenser).filter_by(id=disp).first()
    if not dispenser:
        return "Cannot test dispenser. Incorrect dispenser."

    try:
        app.mixer.dispense_ml(dispenser, app.options.test_dispense_ml)
    except BartendroBrokenError:
        raise InternalServerError

    return ""

@app.route('/ws/clean')
def ws_dispenser_clean():
    if app.options.must_login_to_dispense and not current_user.is_authenticated():
        return "login required"

    if app.globals.get_state() == fsm.STATE_ERROR:
        return "error state"

    try:
        app.mixer.clean()
    except BartendroCantPourError as err:
        raise BadRequest(err)
    except BartendroBrokenError as err:
        raise InternalServerError(err)
    except BartendroBusyError as err:
        raise ServiceUnavailable(err)

    return ""

@app.route('/ws/clean/right')
def ws_dispenser_clean_right():
    if app.options.must_login_to_dispense and not current_user.is_authenticated():
        return "login required"

    if app.globals.get_state() == fsm.STATE_ERROR:
        return "error state"

    try:
        app.mixer.clean_right()
    except BartendroCantPourError as err:
        raise BadRequest(err)
    except BartendroBrokenError as err:
        raise InternalServerError(err)
    except BartendroBusyError as err:
        raise ServiceUnavailable(err)
    return ""

@app.route('/ws/clean/left')
def ws_dispenser_clean_left():
    if app.options.must_login_to_dispense and not current_user.is_authenticated():
        return "login required"

    if app.globals.get_state() == fsm.STATE_ERROR:
        return "error state"

    try:
        app.mixer.clean_left()
    except BartendroCantPourError as err:
        raise BadRequest(err)
    except BartendroBrokenError as err:
        raise InternalServerError(err)
    except BartendroBusyError as err:
        raise ServiceUnavailable(err)

    return ""
