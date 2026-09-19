# -*- coding: utf-8 -*-
import json
import os
import sqlite3
import shutil
from time import time
from tempfile import mktemp
from sqlalchemy import asc, func
from bartendro import app, db, images, mixer, sounds
from flask import Flask, request
from flask_login import logout_user
from werkzeug.exceptions import InternalServerError, BadRequest
from bartendro.model.option import Option
from bartendro.options import bartendro_options

import logging

log = logging.getLogger('bartendro')
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.auth import admin_required
from bartendro.schema import (ImageSaved, Ok, Outcome, SystemOptions,
                              OptionsResponse, OptionsSaved, DisplayOptions,
                              UploadAccepted, OptionsSave, UploadConfirm,
                              Sound, SoundList)

DB_BACKUP_DIR = '.db-backups'

# What the drinks screen is allowed to know. An explicit allowlist rather than
# a denylist: the options table holds the admin username and password, and a
# new option added later must not leak simply because nobody remembered to
# exclude it.
DISPLAY_OPTIONS = (
    # The heading at the top of every screen, so the kiosk -- which is not
    # logged in and cannot read /ws/options -- knows what to call itself.
    'machine_name',
    'metric',
    'currency_symbol',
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
    'guests_may_add_glasses',
    'ask_for_photo',
    'ask_for_email',
    'ask_for_pin',
    'ask_for_phone',
    'ask_for_weight',
    'ask_for_sex',
    'show_bac',
    'bac_cutoff',
    'guest_idle_seconds',
    # The welcome screen has to know what a tap can mean before it can ask.
    'nfc_enabled',
    'nfc_glasses',
    'nfc_wristbands',
    # The dispensers page is a staff page, so it reads its settings from here
    # rather than from the admin-only options endpoint.
    'manual_pump_control',
    # The menu refuses an overfilling drink before it asks the pumps to pour
    # one, so it has to know which ceiling the bar is using.
    'exact_glass_sizes',
    # The kiosk is what makes the noises, so it needs to be told which.
    'sound_glass_claimed',
    'sound_glass_unassigned',
    'sound_glass_scanned',
    'sound_bac_cutoff',
    'sound_lucky_drink',
    'sound_shot',
    'background_image',
    'background_darken',
    'background_blur',
    'card_opacity',
    'primary_color',
    'bill_murray',
    'bill_murray_chance',
    'max_ingredient_ml',
)

#: Sent to the drinks screen but not settings: worked out fresh each time from
#: the state of the machine, so there is nothing for anybody to configure.
COMPUTED = {'max_dispense_ml', 'tequila_ingredient_id'}


def loaded_tequila_id():
    """Which ingredient a shot of tequila would pour from, or 0.

    Matched on the name, and on the names of the categories above it, so a
    dispenser loaded with "Espolon Blanco" answers because it sits under
    Tequila in the ingredient tree. Crude, and deliberately so: the alternative
    is a "this is a tequila" flag on every ingredient, which is a schema change
    and a screenful of admin for one joke.

    Not filtered by the liquid-level sensors. A bottle the sensor calls empty
    still has a dispenser assigned, and the pour itself refuses on its own --
    better that than the joke silently never firing because of a sensor nobody
    has calibrated.
    """
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.ingredient import Ingredient

    for disp in db.session.query(Dispenser).order_by(Dispenser.id).all():
        seen = set()
        ing = db.session.get(Ingredient, disp.ingredient_id)
        while ing is not None and ing.id not in seen:
            if 'tequila' in (ing.name or '').lower():
                return disp.ingredient_id
            seen.add(ing.id)
            ing = db.session.get(Ingredient, ing.parent_id) if ing.parent_id else None
    return 0


@app.route('/ws/display-options')
@api.validate(resp=Spec(HTTP_200=DisplayOptions))
def ws_display_options():
    """Presentation settings for the customer-facing screen.

    Deliberately public: the kiosk is not logged in, so it could not read
    /ws/options, which is why these settings were being ignored entirely.
    """

    # Same guard as the save below, for the same reason: app.options is built
    # by load_options() at boot, and until it has run there is nothing to read.
    # On a real machine that means startup failed and before_request is already
    # refusing everything -- and the drinks screen falling back to the shipped
    # defaults is a better answer than a 500 either way, since a customer
    # staring at a blank menu learns nothing.
    options = getattr(app, 'options', None)
    data = {key: getattr(options, key, bartendro_options.get(key))
            for key in DISPLAY_OPTIONS}

    # A name somebody cleared is not an empty heading at the top of every
    # screen. The fallback is here rather than in the browser so the shipped
    # name is written down once: the settings field still shows the blank that
    # was typed, and every screen shows something.
    if not (data.get('machine_name') or '').strip():
        data['machine_name'] = bartendro_options['machine_name']

    # Not an option: the absolute failsafe, which nothing may exceed even in a
    # batch. Sent so the screen can warn before the machine refuses.
    data['max_dispense_ml'] = mixer.MAX_DISPENSE
    data['tequila_ingredient_id'] = loaded_tequila_id()

    # The 0/1 the database stores becomes a real boolean here, because the
    # model says which of these are flags.
    return DisplayOptions(**data)


# Split into two views: one URL, but a read and a write answer with different
# shapes, and a single function cannot declare both.

@app.route('/ws/options', methods=["GET"])
@admin_required
@api.validate(resp=Spec(HTTP_200=OptionsResponse))
def ws_options_get():
    """Every option, typed."""

    # Only rows the defaults know about, and each left as text for the model to
    # convert. What was here read `bartendro_options[o.key]` to pick a
    # conversion, and on a key that is not in the defaults it fell through
    # `except KeyError: pass` to `data[o.key] = value` -- filing the *previous*
    # row's value under this row's name.
    data = {o.key: o.value
            for o in Option.query.order_by(asc(func.lower(Option.key)))
            if o.key in bartendro_options}
    return OptionsResponse(options=SystemOptions(**data))


@app.route('/ws/options', methods=["POST"])
@admin_required
@api.validate(json=OptionsSave, resp=Spec(HTTP_200=OptionsSaved))
def ws_options_save():
    """Write the options that were sent, and only those."""

    body = request.context.json
    if body.logout:
        logout_user()

    # exclude_unset, so this stays a patch: the model names every option and
    # would otherwise hand back a full set of defaults to write over the lot.
    # The values arrive typed, so a number sent as a string is stored as the
    # number load_options() expects to read back.
    data = body.options.model_dump(exclude_unset=True)

    # The in-memory copy of the settings the rest of the process reads, built
    # by load_options() at boot. Absent only before that has run, which on a
    # real machine means startup failed and before_request is already refusing
    # everything -- so this guard fixes nothing a customer would ever see. What
    # it does fix is that writing the database used to depend on it, which made
    # this endpoint impossible to test at all: every save raised AttributeError
    # after the rows had already been written, so the settings page had no
    # coverage whatsoever.
    in_memory = getattr(app, 'options', None)

    # Update only the keys actually sent. This used to delete the whole options
    # table and rewrite it from the payload, which meant any partial save
    # silently destroyed every option the client did not happen to include --
    # the wifi configuration among them, stranding a headless machine on its
    # own hotspot at the next boot. It also made saving one switch rewrite
    # every row, which matters on an SD card.
    for key, value in data.items():
        # The column is text and load_options() reads a flag back with int(),
        # so a bool is stored as 1/0. Without this the skip below never fired
        # for a flag: the stored form of True is "1", which never matches
        # str(True), and every save of a switch rewrote the row.
        if isinstance(value, bool):
            value = int(value)

        option = Option.query.filter_by(key=key).first()
        if option:
            # Skip writes that change nothing, so a live-updating UI does not
            # churn the card re-saving values that already match.
            if str(option.value) == str(value):
                continue
            option.value = value
        else:
            db.session.add(Option(key, value))
        if in_memory is not None:
            setattr(in_memory, key, value)

    db.session.commit()
    try:
        import uwsgi
        uwsgi.reload()
        reload = True
    except ImportError:
        reload = False
    return OptionsSaved(reload=reload)

@app.route('/ws/upload', methods=["POST"])
@admin_required
@api.validate(resp=Spec(HTTP_200=UploadAccepted))
def ws_upload():
    """Take a database file and check it parses. Nothing is replaced yet."""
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

    # This used to json.dumps a string that was itself JSON, so the body was a
    # quoted blob the caller had to parse twice. api.ts carried the workaround.
    return UploadAccepted(file_name=file_name)
@app.route('/ws/upload/confirm', methods=["POST"])
@admin_required
@api.validate(json=UploadConfirm, resp=Spec(HTTP_200=Outcome))
def ws_upload_confirm():
    """Put an uploaded database in place, keeping the old one."""

    file_name = request.context.json.file_name

    log.info("Moving %s into place", file_name)

    if not os.path.exists(DB_BACKUP_DIR):
        try:
            os.mkdir(DB_BACKUP_DIR)
        except OSError as err:
            return Outcome(ok=False, message="Cannot create the backup directory: %s" % err)

    # Flush anything the ORM is still holding before the file moves out from
    # underneath it. This was db.session.bind.dispose(), and `bind` is None on
    # SQLAlchemy 2.x -- restoring a backup raised AttributeError every time.
    db.session.commit()
    db.engine.dispose()

    try:
        shutil.move("bartendro.db", os.path.join(DB_BACKUP_DIR, "%d.db" % int(time())))
    except OSError as err:
        return Outcome(ok=False, message="Cannot back up the current database: %s" % err)
    try:
        shutil.move(file_name, "bartendro.db")
    except OSError as err:
        return Outcome(ok=False, message="Cannot put the new database in place: %s" % err)

    mc = app.mc
    mc.delete("top_drinks")
    mc.delete("other_drinks")
    mc.delete("available_drink_list")
    return Outcome(ok=True)

# --- the picture behind the menu --------------------------------------------


def _set_option(key, value):
    """Write one option to the table and to the copy the process is reading."""
    row = Option.query.filter_by(key=key).first()
    if row:
        row.value = value
    else:
        db.session.add(Option(key, value))
    in_memory = getattr(app, 'options', None)
    if in_memory is not None:
        setattr(in_memory, key, value)
    db.session.commit()


@app.route('/ws/sounds')
@admin_required
@api.validate(resp=Spec(HTTP_200=SoundList))
def ws_sounds_list():
    """Every clip this machine could be told to play.

    Shipped and uploaded in one list, because somebody assigning a sound to a
    moment has no reason to care which half of the machine the file came from.
    """
    return SoundList(sounds=[
        Sound(url=url, name=name, uploaded=is_upload)
        for url, name, is_upload in sounds.catalogue()
    ])


@app.route('/ws/sounds', methods=['POST'])
@admin_required
@api.validate(resp=Spec(HTTP_200=ImageSaved))
def ws_sound_upload():
    """Add a clip of the bar's own.

    Kept under its uploaded name rather than renamed to the moment it is for:
    one clip may end up on two moments, and a file called `doorbell.mp3` is
    what somebody recognises in a list weeks later.

    Nothing is assigned by uploading. Putting a new file straight onto the
    moment somebody happened to be looking at would be a surprising thing for
    "upload" to do.
    """
    return ImageSaved(url=sounds.save_upload(request.files.get('file')))


@app.route('/ws/sounds', methods=['DELETE'])
@admin_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_sound_delete():
    """Throw away an uploaded clip, and forget every moment it was on.

    The options go first. A setting pointing at a file that is not there any
    more is a moment that has silently stopped making a noise, and silence
    that nobody chose is the one failure this whole screen exists to prevent.
    """
    url = (request.args.get('url') or '').strip()
    if not url.startswith(sounds.URL_PREFIX):
        raise BadRequest("That is not a sound this bar uploaded")

    for key in bartendro_options:
        if key.startswith('sound_') and getattr(app.options, key, '') == url:
            _set_option(key, '')

    sounds.remove_upload(url)
    return Ok()


@app.route('/ws/background', methods=['POST'])
@admin_required
@api.validate(resp=Spec(HTTP_200=ImageSaved))
def ws_background_save():
    """Put a picture behind the drinks menu.

    Stored larger than a drink photograph, because it fills a screen rather
    than a card -- but still bounded, since the machine serves it over its own
    access point.

    Kept as an option rather than a row of its own: there is exactly one, and a
    table with one row in it is a table somebody has to remember exists.

    Either a file or an address to fetch it from, as the drink and ingredient
    pictures take. More use here than there, in fact: a background is the one
    picture nobody has already got on the tablet they are standing at.
    """
    source_url = request.form.get('url')
    if source_url:
        url = images.save_from_url('background', 0, 'light', source_url,
                                   max_edge=images.BACKGROUND_EDGE)
    else:
        url = images.save_upload('background', 0, 'light',
                                 request.files.get('file'),
                                 max_edge=images.BACKGROUND_EDGE)
    previous = (Option.query.filter_by(key='background_image').first() or None)
    old = previous.value if previous else ''
    # Compared without the ?v= fingerprint, which is the whole point of it:
    # every background is stored under the one name, so a replacement of the
    # same format lands at the same path and differs only in that. Comparing
    # the addresses as stored made them look like two files and deleted the
    # one just written, leaving the option pointing at nothing.
    if old and old.split('?', 1)[0] != url.split('?', 1)[0]:
        images.remove_upload(old)
    _set_option('background_image', url)
    return ImageSaved(url=url)


@app.route('/ws/background', methods=['DELETE'])
@admin_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_background_clear():
    """Back to the plain background. The file goes with it."""
    row = Option.query.filter_by(key='background_image').first()
    if row and row.value:
        images.remove_upload(row.value)
    _set_option('background_image', '')
    return Ok()
