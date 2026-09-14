# -*- coding: utf-8 -*-
"""Web services for choosing between running our own AP and joining a network."""

import json

from flask import request
from flask_login import login_required
from werkzeug.exceptions import BadRequest, InternalServerError, ServiceUnavailable

from bartendro import app, db, network
from bartendro.model.option import Option
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.schema import (NetworkStatus, NetworkApplyResult, WifiScan,
                              NetworkApplying)


def _json(payload, code=200):
    return json.dumps(payload), code, {'Content-Type': 'application/json'}


def _save_options(values):
    """Upsert individual option rows.

    Deliberately not the delete-and-rewrite that /ws/options does: that would
    take the whole options table with it if this request raced a save from the
    options page.
    """

    for key, value in values.items():
        option = Option.query.filter_by(key=key).first()
        if option:
            option.value = value
        else:
            db.session.add(Option(key, value))
        setattr(app.options, key, value)
    db.session.commit()


@app.route('/ws/network')
@login_required
@api.validate(resp=Spec(HTTP_200=NetworkStatus))
def ws_network_status():
    try:
        state = network.status()
    except network.NetworkError as e:
        raise InternalServerError(str(e))

    options = app.options
    state.update({
        "configured_mode": getattr(options, "wifi_mode", network.MODE_AP),
        "configured_ssid": getattr(options, "wifi_ssid", "") or "",
        "hidden": bool(getattr(options, "wifi_hidden", False)),
        "ap_ssid": getattr(options, "ap_ssid", "bartendro") or "bartendro",
        # Never hand the passwords back out; the UI only needs to know whether
        # one is set so it can show a placeholder rather than an empty box.
        "ap_secured": bool(getattr(options, "ap_passwd", "")),
        "wifi_passwd_set": bool(getattr(options, "wifi_passwd", "")),
        "ap_ip": network.AP_IP,
    })
    state["last_result"] = network.last_result()
    return NetworkStatus(**state)


@app.route('/ws/network/scan')
@login_required
@api.validate(resp=Spec(HTTP_200=WifiScan))
def ws_network_scan():
    try:
        return WifiScan(networks=network.scan())
    except network.NetworkError as e:
        raise ServiceUnavailable(str(e))


@app.route('/ws/network/result')
@login_required
@api.validate(resp=Spec(HTTP_200=NetworkApplyResult))
def ws_network_result():
    """Poll target after a mode switch, once the operator is back on the box."""

    return NetworkApplyResult(**network.last_result())


@app.route('/ws/network', methods=["POST"])
@login_required
@api.validate(resp=Spec(HTTP_200=NetworkApplying))
def ws_network_save():
    data = request.json or {}
    mode = data.get("mode", network.MODE_AP)
    if mode not in (network.MODE_AP, network.MODE_CLIENT):
        raise BadRequest("mode must be 'ap' or 'client'")

    options = app.options
    ap_ssid = (data.get("ap_ssid") or getattr(options, "ap_ssid", "") or "bartendro").strip()

    # A blank password field means "leave it alone", not "remove it" -- the GET
    # never returns the current one, so the UI cannot round-trip it.
    ap_psk = data.get("ap_passwd")
    if ap_psk is None:
        ap_psk = getattr(options, "ap_passwd", "") or ""

    ssid = (data.get("ssid") or "").strip()
    psk = data.get("passwd")
    if psk is None:
        psk = getattr(options, "wifi_passwd", "") or ""
    hidden = bool(data.get("hidden", getattr(options, "wifi_hidden", False)))

    if mode == network.MODE_CLIENT and not ssid:
        raise BadRequest("an SSID is required to join a network")

    if ap_psk and len(ap_psk) < 8:
        raise BadRequest("AP password must be at least 8 characters")

    # Persist only once the switch actually lands, so a failed join does not
    # leave the box set to reboot into a network it cannot reach.
    def persist():
        # Runs on the worker thread, which has no request context of its own,
        # and stores the flag as 0/1 because load_options() int()s it back.
        with app.app_context():
            _save_options({
                "wifi_mode": mode,
                "wifi_ssid": ssid,
                "wifi_passwd": psk,
                "wifi_hidden": 1 if hidden else 0,
                "ap_ssid": ap_ssid,
                "ap_passwd": ap_psk,
            })

    try:
        network.apply_async(mode, ssid, psk, hidden, ap_ssid, ap_psk,
                            on_success=persist)
    except network.NetworkError as e:
        raise ServiceUnavailable(str(e))

    return NetworkApplying(
        mode=mode,
        target=ssid if mode == network.MODE_CLIENT else ap_ssid,
        ap_ip=network.AP_IP,
    )
