# -*- coding: utf-8 -*-
"""Introducing a screen to the bar.

An admin makes a code with a screen in front of them; somebody types it into
that screen; the screen carries a token from then on. See bartendro/pairing.py
for why any of this exists and what it deliberately does not do.

The asymmetry here is the point. Making a code is admin-only, because deciding
that a screen may pour is running the bar. Redeeming one is open, because the
screen redeeming it is by definition not yet anything -- it has no cookie and
nobody is logged into it, which is the state pairing exists to get it out of.
The code is what stands in for authority, so it is short-lived, single use, and
slowed down when guessed at.
"""

from time import time
from typing import List

from flask import after_this_request, request
from flask_login import current_user
from spectree import Response as Spec
from werkzeug.exceptions import BadRequest, NotFound, TooManyRequests

from bartendro import app, db, pairing
from bartendro.auth import admin_required
from bartendro.model.device import Device, DEVICE_ROLES, ROLE_CONTROL
from bartendro.model.user import User
from bartendro.schema import (Device as DeviceOut, DeviceList, Ok,
                              PairingOffer, PairingRequest, PairingWanted,
                              Session)
from bartendro.spec import api
from bartendro.view.ws.misc import session_for


def _out(device, here=None):
    who = db.session.get(User, device.paired_by) if device.paired_by else None
    return DeviceOut(
        id=device.id,
        name=device.name or '',
        role=device.role or ROLE_CONTROL,
        paired_by=(who.name if who else ''),
        created_at=device.created_at or 0,
        last_seen=device.last_seen or 0,
        is_this_one=bool(here is not None and here.id == device.id),
    )


@app.route('/ws/devices')
@admin_required
@api.validate(resp=Spec(HTTP_200=DeviceList))
def ws_devices_list():
    """Every screen the bar has paired, newest first."""
    here = pairing.this_device()
    rows = (db.session.query(Device)
            .order_by(Device.last_seen.desc(), Device.id.desc()).all())
    return DeviceList(devices=[_out(row, here) for row in rows])


@app.route('/ws/devices/code', methods=['POST'])
@admin_required
@api.validate(json=PairingWanted, resp=Spec(HTTP_200=PairingOffer))
def ws_pairing_code():
    """A code for the screen standing in front of you.

    The name and the role are settled here rather than by the device redeeming
    the code. The admin knows which screen this is; a screen allowed to name
    its own role would name the one that can pour.
    """
    body = request.context.json
    role = body.role if body.role in DEVICE_ROLES else ROLE_CONTROL
    name = (body.name or '').strip()
    if not name:
        raise BadRequest("Give the screen a name you would recognise it by")

    now = int(time())
    plain, hashed = pairing.new_code()
    db.session.add(pairing.PairingCode(
        code_hash=hashed, name=name, role=role,
        made_by=current_user.id if current_user.is_authenticated else None,
        created_at=now, expires_at=now + pairing.CODE_SECONDS))
    db.session.commit()

    # The only moment it exists in the clear.
    return PairingOffer(code=plain, expires_at=now + pairing.CODE_SECONDS,
                        name=name, role=role)


@app.route('/ws/devices/pair', methods=['POST'])
@api.validate(json=PairingRequest, resp=Spec(HTTP_200=Session))
def ws_pair():
    """Redeem a code, and become one of the bar's screens.

    Deliberately open, like the login beside it: a screen being paired has no
    cookie and nobody logged into it, which is the state this gets it out of.

    Slowed rather than counted, and for the whole machine rather than per
    caller -- there is no account to count against yet, and Caddy makes every
    request arrive from the same address. See pairing.Throttle.
    """
    now = int(time())
    waiting = pairing.codes.blocked_for(now)
    if waiting:
        raise TooManyRequests(
            "Too many wrong codes. Try again in %d seconds." % waiting)

    try:
        device, token = pairing.redeem(request.context.json.code, now)
    except ValueError as err:
        wait = pairing.codes.failed(now)
        if wait:
            raise TooManyRequests(
                "Too many wrong codes. Try again in %d seconds." % wait)
        raise BadRequest(str(err))

    pairing.codes.passed()

    @after_this_request
    def remember(answer):
        return pairing.remember(answer, token)

    return session_for()


@app.route('/ws/devices/<int:device_id>', methods=['DELETE'])
@admin_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_device_revoke(device_id):
    """Send a screen back to being anonymous.

    The row is what the cookie names, so deleting it is the whole of revoking:
    the browser keeps a token that now means nothing, and is told to drop it
    the next time it asks who it is.
    """
    device = db.session.get(Device, device_id)
    if device is None:
        raise NotFound("No such device: %d" % device_id)

    db.session.delete(device)
    db.session.commit()
    return Ok()
