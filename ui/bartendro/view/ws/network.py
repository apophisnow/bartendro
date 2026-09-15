# -*- coding: utf-8 -*-
"""Web services for choosing between running our own AP and joining a network."""

from flask import request
from werkzeug.exceptions import BadRequest, InternalServerError, ServiceUnavailable

from bartendro import app, db, network
from bartendro.model.option import Option
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.auth import admin_required
from bartendro.schema import (NetworkStatus, NetworkApplyResult, WifiScan,
                              NetworkApplying, NetworkConfig)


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
@admin_required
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
@admin_required
@api.validate(resp=Spec(HTTP_200=WifiScan))
def ws_network_scan():
    try:
        return WifiScan(networks=network.scan())
    except network.NetworkError as e:
        raise ServiceUnavailable(str(e))


@app.route('/ws/network/result')
@admin_required
@api.validate(resp=Spec(HTTP_200=NetworkApplyResult))
def ws_network_result():
    """Poll target after a mode switch, once the operator is back on the box."""

    return NetworkApplyResult(**network.last_result())


@app.route('/ws/network', methods=["POST"])
@admin_required
@api.validate(json=NetworkConfig, resp=Spec(HTTP_200=NetworkApplying))
def ws_network_save():
    # The two modes are a Literal on the model, so a third one is refused
    # before this runs -- what used to be a hand-written 400 here.
    config = request.context.json
    sent = config.model_fields_set
    mode = config.mode

    options = app.options
    ap_ssid = (config.ap_ssid or getattr(options, "ap_ssid", "") or "bartendro").strip()

    # A password left out of the body keeps the stored one; sent blank, it is
    # erased. The GET never returns the current password, so the UI cannot
    # round-trip it -- which makes "absent" and "empty" two different asks, and
    # is why this reads what arrived rather than whether the value is falsy.
    ap_psk = (config.ap_passwd if 'ap_passwd' in sent
              else getattr(options, "ap_passwd", "") or "")

    ssid = config.ssid.strip()
    psk = (config.passwd if 'passwd' in sent
           else getattr(options, "wifi_passwd", "") or "")
    hidden = (config.hidden if 'hidden' in sent
              else bool(getattr(options, "wifi_hidden", False)))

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
