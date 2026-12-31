# -*- coding: utf-8 -*-
import os
from time import sleep, time
import json
import threading
import subprocess
import logging
from werkzeug.exceptions import (ServiceUnavailable, InternalServerError,
                                 BadRequest, Unauthorized)
from bartendro import app, db, changes, stepup, SQLALCHEMY_DATABASE_FILE, fsm, images
from bartendro.build import app_build
from flask import request, Response, stream_with_context
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.auth import admin_required, staff_required
from bartendro.schema import (Ok, Outcome, Status, Session, Restarting,
                              Credentials, ImageSaved)
from flask_login import login_user, logout_user, login_required, current_user
from bartendro.model.user import ROLE_GUEST
from bartendro.auth import authenticate
from bartendro.error import BartendroBusyError, BartendroBrokenError, BartendroCantPourError
import sqlite3

log = logging.getLogger('bartendro')

@app.route('/ws/reset', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_reset():
    from bartendro.global_lock import BartendroLock
    from bartendro.view.ws.drink import _invalidate_menu_cache
    try:
        with BartendroLock(app.globals):
            app.driver.reset()
            app.mixer.disp_count = app.driver.count()
            _invalidate_menu_cache()
            app.mixer.reset()
    except BartendroBusyError as err:
        raise ServiceUnavailable(str(err)) from err
    return Ok()

@app.route('/ws/test', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Outcome))
def ws_test_chain():
    """Ask every pump that should be there to say something, and report the first that will not.

    Asked rather than pinged, and the difference is the whole worth of this
    button: a ping is answered by one byte, the byte meaning yes is 0x00, and
    an empty port reads as zeros. So this used to pass on a machine with
    nothing plugged into it at all -- which is the one occasion somebody
    presses it. See `RouterDriver.answers`.
    """
    driver = app.driver
    for disp in range(driver.count()):
        # A position nothing is plugged into has nothing to answer with.
        if not driver.has_dispenser(disp):
            continue
        if not driver.answers(disp):
            log.error("Dispenser %d would not answer" % (disp + 1))
            return Outcome(ok=False, message="Dispenser %d did not answer." % (disp + 1))

    return Outcome(ok=True)

@app.route('/ws/checklevels', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Ok))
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

    return Ok()

@app.route('/ws/download/bartendro.db')
@admin_required
def ws_download_db():

    # Flush anything the ORM is still holding, so the snapshot below includes
    # it. The old code called db.session.bind.dispose(), but `bind` is None on
    # SQLAlchemy 2.x and that raised AttributeError before reading a byte.
    db.session.commit()

    # Take the copy through SQLite's own serializer rather than reading the
    # file: it yields a consistent snapshot even if a write lands mid-backup,
    # where a plain read can catch the file torn between pages.
    try:
        con = sqlite3.connect(SQLALCHEMY_DATABASE_FILE)
        try:
            db_data = con.serialize()
        finally:
            con.close()
    except (sqlite3.Error, OSError) as e:
        raise ServiceUnavailable("Error: downloading database failed: %s" % e)

    r = Response(db_data, mimetype='application/x-sqlite3')
    # Without this the browser renders the bytes instead of saving them.
    r.headers['Content-Disposition'] = 'attachment; filename="bartendro.db"'
    r.headers['Content-Length'] = str(len(db_data))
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
@api.validate(resp=Spec(HTTP_200=Status))
def ws_status():
    """Whether the machine can pour right now, and why not if it cannot.

    Public and cheap: the UI polls this, and a customer staring at a screen
    that says nothing is worse than one that says the bot is in trouble.
    """
    startup_err = getattr(app, 'startup_err', '')
    if startup_err:
        return Status(
            state='error',
            ok=False,
            busy=False,
            message=startup_err,
            dispensers=0,
            software_only=bool(getattr(app, 'software_only', 0)),
            revision=changes.revision(),
            build=app_build(),
        )

    try:
        raw = app.globals.get_state()
    except Exception:
        raw = fsm.STATE_ERROR

    state = STATE_NAMES.get(raw, "error")
    # What answered, not how many positions the chain has: a person reading
    # "15" while one pump sits unplugged learns nothing.
    try:
        count = app.driver.found()
    except Exception:
        count = 0

    return Status(
        state=state,
        ok=state not in ('error',),
        busy=state == 'pouring',
        message=STATE_MESSAGES.get(state, ''),
        dispensers=count,
        software_only=bool(getattr(app, 'software_only', 0)),
        revision=changes.revision(),
        # Set in the environment rather than chosen in the settings. Worth
        # saying, or the toggle looks broken: it can ask for hardware all it
        # likes while a file in /etc/default insists otherwise.
        simulate_forced=bool(int(os.environ.get('BARTENDRO_SOFTWARE_ONLY') or 0)),
        build=app_build(),
    )


@app.route('/ws/changes')
def ws_change_stream():
    """Tell every screen when something on the machine has changed.

    The number and nothing else -- see changes.py for why it is one number and
    not a topic per kind of thing. A screen reads its own data again when the
    number moves; what that data is remains the screen's business, exactly as
    it is on a first load.

    Server-sent events, for the same three reasons the scan stream gives: the
    traffic is one way, EventSource reconnects by itself when the machine
    restarts mid-party, and nothing in the stack has to learn an upgrade.

    Public, like /ws/status beside it. It carries a count of writes, which
    tells a listener that the bar is busy and nothing whatever about what
    anybody poured or who is logged in. An unpaired screen showing the menu is
    exactly the screen this exists for.

    `id:` on each frame, so a browser that drops the connection sends the
    number back as Last-Event-ID and is answered immediately if it missed
    something -- which is the case this has to get right, a tablet whose wifi
    came and went during a change nobody is going to make again.
    """

    # Last-Event-ID is the reconnect; ?since= is the first connection, where
    # the screen already has data and knows which revision it goes with.
    resume = request.headers.get('Last-Event-ID') or request.args.get('since')
    try:
        seen = int(resume)
    except (TypeError, ValueError):
        seen = changes.revision()

    @stream_with_context
    def stream():
        nonlocal seen
        # Said up front so a browser knows it is connected, and carrying the
        # number so a screen that asked for no particular one still learns
        # where the count stands.
        yield "event: ready\ndata: %s\n\n" % json.dumps(
            {"revision": changes.revision()})
        while True:
            now = changes.wait(seen)
            if now == seen:
                # A comment. Keeps the connection open, and is how a write to
                # a browser that has gone away finally fails.
                yield ": .\n\n"
                continue
            seen = now
            yield "id: %d\nevent: change\ndata: %s\n\n" % (
                now, json.dumps({"revision": now}))

    return Response(stream(), mimetype='text/event-stream', headers={
        'Cache-Control': 'no-cache',
        # Means nothing to Caddy, which flushes this as it is written, and
        # everything to nginx, which would otherwise hold each frame until a
        # buffer filled. Same reasoning as the scan stream.
        'X-Accel-Buffering': 'no',
    })


def session_for():
    """This browser's session, for whoever is holding it.

    Nobody logged in reads as a guest rather than as a blank: an anonymous
    browser may do exactly what a guest may do -- read the menu, and pour if
    the machine allows it -- so a screen asks one question instead of two.
    """
    # Imported here rather than at the top for the same reason `held_glass` is
    # below: that module imports this one, and the two would otherwise have to
    # be ordered by hand in bartendro/__init__.
    from bartendro.view.ws.setup import setup_pending, claimed_by_somebody_else
    from bartendro import pairing

    pending = setup_pending()
    taken = pending and claimed_by_somebody_else()

    # Which screen this is, as opposed to who is standing at it. Sent whether
    # or not the bar is enforcing pairing, so the settings page can show what
    # would happen before the switch is turned on.
    here = pairing.this_device()
    device = here.role if here else ''
    device_name = (here.name or '') if here else ''
    required = pairing.enforced()
    # Whether the bar has said which screen is the machine's own. Asked of
    # every session because every screen needs it to know whether the reader is
    # anywhere near it, and it is one indexed row either way -- the same page
    # load already costs several.
    controlled = pairing.any_control()

    if not current_user.is_authenticated:
        return Session(authenticated=False, role=ROLE_GUEST,
                       setup_pending=pending, setup_taken=taken,
                       device=device, device_name=device_name,
                       devices_required=required,
                       control_paired=controlled)

    # Imported here rather than at the top, as the blood-alcohol views are:
    # that module imports this one for exactly this function, and the two
    # would otherwise have to be ordered by hand in bartendro/__init__.
    from bartendro.view.ws.vessel import held_glass, pour_ceiling

    glass = held_glass(current_user)
    return Session(
        authenticated=True,
        user=current_user.name or '',
        user_id=current_user.id or 0,
        role=current_user.role,
        # Sent with the session so the bar screen can show whose evening this
        # is without fetching the account behind it on every page load.
        photo=current_user.photo or '',
        # Nobody's glass, or nobody's measurement, both read as 0: no ceiling,
        # which is what every machine did before glasses could say how big
        # they were.
        # What the glass will take rather than what it holds, so every screen
        # that draws against this -- the menu, the shots page, the overfill
        # offer -- gets the bar's ceiling without knowing the rule. See
        # pour_ceiling in view/ws/vessel.py.
        glass_capacity_ml=pour_ceiling(glass.capacity_ml if glass else 0),
        setup_pending=pending,
        setup_taken=taken,
        device=device,
        device_name=device_name,
        devices_required=required,
        control_paired=controlled,
        has_pin=bool(current_user.has_pin),
        pin_verified=stepup.verified(),
    )


@app.route('/ws/session')
@api.validate(resp=Spec(HTTP_200=Session))
def ws_session():
    """Who this browser is logged in as.

    The UI used to answer this by requesting an admin endpoint and sniffing the
    content type of whatever came back, which silently mistook a JSON body
    served as text/html for a login page. An explicit endpoint that always
    answers 200 leaves nothing to infer.
    """
    return session_for()


@app.route('/ws/session', methods=['POST'])
@api.validate(json=Credentials, resp=Spec(HTTP_200=Session))
def ws_session_start():
    """Log in, and say who that turned out to be.

    JSON rather than a form posted at a Jinja page, which is what the frontend
    had to do -- it could not read the answer either, since success was a
    redirect and failure was a re-rendered HTML page, so it logged in and then
    asked a second endpoint who it was.

    A wrong password is a 401 with nothing in it. Which of the name and the
    password was wrong is not the asker's business.
    """
    body = request.context.json
    user = authenticate(body.name, body.password)
    if user is None:
        raise Unauthorized("That name and password do not go together")

    login_user(user)
    user.last_seen = int(time())
    db.session.commit()
    return session_for()


@app.route('/ws/session', methods=['DELETE'])
@api.validate(resp=Spec(HTTP_200=Session))
def ws_session_end():
    """Log out. Answers with the session that is left, which is nobody's."""
    logout_user()
    # The PIN mark goes too. A browser the next guest picks up must not
    # inherit the last one's proof.
    stepup.forget()
    return session_for()


@app.route('/ws/restart', methods=['POST'])
@admin_required
@api.validate(resp=Spec(HTTP_200=Restarting))
def ws_restart():
    """Start the server again, a moment from now.

    Some things are settled once, when the process comes up: whether there is
    hardware, which serial device it is on, how many dispensers answered. A
    setting that changes any of those does nothing until it is read again.

    Deferred onto a thread so this response gets out of the door first --
    restarting mid-request would look like the machine had crashed, which is
    exactly what someone pressing this is trying not to cause.
    """
    def worker():
        sleep(1)
        try:
            subprocess.Popen(['systemctl', 'restart', 'bartendro'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as err:  # noqa: BLE001 -- there is nobody left to tell
            log.error("Could not restart: %s", err)

    threading.Thread(target=worker, name="bartendro-restart", daemon=True).start()
    return Restarting()


@app.route('/ws/image/original')
@login_required
@api.validate(resp=Spec(HTTP_200=ImageSaved))
def ws_image_original():
    """The uncropped picture behind a stored one, for framing it again.

    Answers with the address of the original beside a stored picture, or with
    an empty one where there is none -- everything stored before originals
    were kept, which is most of what is on a machine that has been running a
    while.

    Takes the picture's own address rather than a row id and a theme, because
    the four places that store a picture name theirs four different ways and
    all four end up holding the address. The address is checked against the
    image store before anything is looked for: what arrives here was typed by
    a browser, and `drinks/../../etc/passwd` is a perfectly ordinary-looking
    path.
    """
    return ImageSaved(url=images.original_of(request.args.get('url', '')))
