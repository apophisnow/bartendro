# -*- coding: utf-8 -*-
import json
import os
import sqlite3
import shutil
from time import time
from tempfile import mktemp
from sqlalchemy import asc, func
from bartendro import app, db, mixer
from flask import Flask, request
from flask_login import login_required, logout_user
from werkzeug.exceptions import InternalServerError, BadRequest
from bartendro.model.option import Option
from bartendro.options import bartendro_options

DB_BACKUP_DIR = '.db-backups'

# What the drinks screen is allowed to know. An explicit allowlist rather than
# a denylist: the options table holds the admin username and password, and a
# new option added later must not leak simply because nobody remembered to
# exclude it.
DISPLAY_OPTIONS = (
    'metric',
    'drink_size',
    'taster_size',
    'shot_size',
    'standard_pour_ml',
    'show_strength',
    'show_double',
    'show_size',
    'show_taster',
    'show_feeling_lucky',
    'strength_steps',
    'use_shotbot_ui',
    'must_login_to_dispense',
    'max_ingredient_ml',
)


@app.route('/ws/display-options')
def ws_display_options():
    """Presentation settings for the customer-facing screen.

    Deliberately public: the kiosk is not logged in, so it could not read
    /ws/options, which is why these settings were being ignored entirely.
    """

    options = app.options
    data = {}
    for key in DISPLAY_OPTIONS:
        value = getattr(options, key, bartendro_options.get(key))
        # Booleans come back from the DB as 0/1; hand the UI real booleans so
        # it does not have to guess which options are flags.
        if isinstance(bartendro_options.get(key), bool):
            value = bool(int(value)) if str(value).isdigit() else bool(value)
        data[key] = value

    # Not an option: the absolute failsafe, which nothing may exceed even in a
    # batch. Sent so the screen can warn before the machine refuses.
    data['max_dispense_ml'] = mixer.MAX_DISPENSE

    return json.dumps(data), 200, {'Content-Type': 'application/json'}


@app.route('/ws/options', methods=["POST", "GET"])
@login_required
def ws_options():
    if request.method == 'GET':
        options = Option.query.order_by(asc(func.lower(Option.key)))
        data = {}
        for o in options:
            try:    
                if isinstance(bartendro_options[o.key], int):
                   value = int(o.value)
                elif isinstance(bartendro_options[o.key], str):
                   value = str(o.value)
                elif isinstance(bartendro_options[o.key], boolean):
                   value = boolean(o.value)
                else:
                    raise InternalServerError
            except KeyError:
                pass

            data[o.key] = value

        return json.dumps({ 'options' : data }), 200, {'Content-Type': 'application/json'}
    if request.method == 'POST':
        try:
            data = request.json['options']
            logout = request.json['logout']
        except KeyError:
            raise BadRequest

        if logout: logout_user()

        # Update only the keys actually sent. This used to delete the whole
        # options table and rewrite it from the payload, which meant any
        # partial save silently destroyed every option the client did not
        # happen to include -- the wifi configuration among them, stranding a
        # headless machine on its own hotspot at the next boot. It also made
        # saving one switch rewrite every row, which matters on an SD card.
        for key, value in data.items():
            option = Option.query.filter_by(key=key).first()
            if option:
                # Skip writes that change nothing, so a live-updating UI does
                # not churn the card re-saving values that already match.
                if str(option.value) == str(value):
                    continue
                option.value = value
            else:
                db.session.add(Option(key, value))
            setattr(app.options, key, value)

        db.session.commit()
        try:
            import uwsgi
            uwsgi.reload()
            reload = True
        except ImportError:
            reload = False
        return json.dumps({ 'reload' : reload }), 200, {'Content-Type': 'application/json'}
    raise BadRequest

@app.route('/ws/upload', methods=["POST"])
@login_required
def ws_upload():
    db_file = request.files['file']
    file_name = mktemp()
    try:
        db_file.save(file_name)
    except IOError:
        raise InternalServerError

    try:
        con = sqlite3.connect(file_name)
        cur = con.cursor()    
        cur.execute("SELECT * FROM dispenser")
    except sqlite3.DatabaseError:
        os.unlink(file_name)
        raise BadRequest

    return json.dumps('{ "file_name": "%s" }' % file_name), 200, {'Content-Type': 'application/json'}
@app.route('/ws/upload/confirm', methods=["POST"])
@login_required
def ws_upload_confirm():
    file_name = request.json['file_name']
    print(file_name)
    print("Move file '%s' into place." % file_name)

    if not os.path.exists(DB_BACKUP_DIR):
        try:
            os.mkdir(DB_BACKUP_DIR)
        except OSError:
            return json.dumps({ 'error' : "Cannot create backup dir" }), 200, {'Content-Type': 'application/json'}
    # close the connection to the database to flush anything that might still be in a cache somewhere
    db.session.bind.dispose()

    try:
        shutil.move("bartendro.db", os.path.join(DB_BACKUP_DIR, "%d.db" % int(time())))
    except OSError:
        return json.dumps({ 'error' : "Cannot backup old database" }), 200, {'Content-Type': 'application/json'}
    try:
        shutil.move(file_name, "bartendro.db")
    except OSError:
        return json.dumps({ 'error' : "Cannot backup old database" }), 200, {'Content-Type': 'application/json'}
    mc = app.mc
    mc.delete("top_drinks")
    mc.delete("other_drinks")
    mc.delete("available_drink_list")
    return json.dumps({ 'error' : "" }), 200, {'Content-Type': 'application/json'}