# -*- coding: utf-8 -*-
"""WiFi mode control: run our own access point, or join an existing network.

Bartendro has always brought up its own open AP on 10.0.0.1, which is the right
default at a party with no infrastructure. It is the wrong default on a bench,
where the machine wants to sit on the house network alongside everything else.
This module lets the machine do either, and is driven from the admin UI.

Everything here shells out to NetworkManager, which is the stock network stack
on Raspberry Pi OS bookworm and later.

The dangerous move is switching *to* client mode: the machine is headless, so a
wrong password means nobody can reach it again without pulling the SD card. So a
client switch is always probationary -- if the new network does not hand us an
IP within CLIENT_TIMEOUT, we put the AP back and record why it failed.
"""

import logging
import os
import subprocess
import threading
import time

log = logging.getLogger('bartendro')

AP_CONN = "bartendro-ap"
CLIENT_CONN = "bartendro-client"

# Keep the historic AP address. Caddy answers on 10.0.0.1 and names it in the
# certificate it issues itself, so this is not arbitrary.
AP_IP = "10.0.0.1"
AP_CIDR = "10.0.0.1/24"

MODE_AP = "ap"
MODE_CLIENT = "client"

# How long to let a join attempt run before declaring it failed and falling back.
CLIENT_TIMEOUT = 45
POLL_INTERVAL = 2

# The apply runs on a background thread because the HTTP response has to get out
# the door before the interface goes down under it. The UI polls this afterwards
# (once the operator has rejoined whichever network won) to find out what
# happened.
_state_lock = threading.Lock()
_state = {
    "busy": False,
    "phase": "idle",
    "error": "",
    "target": "",
    "mode": "",
    "finished_at": 0,
}


# Simulation is opt-in and deliberately NOT tied to BARTENDRO_SOFTWARE_ONLY.
# That flag means "no router board", which says nothing about the wifi: a Pi on
# the bench with no dispensers attached still has a real radio worth driving,
# and faking it there would hide genuine NetworkManager problems. Set this only
# to exercise the admin page on a machine with no NetworkManager at all -- and
# note status() already degrades honestly in that case.
simulate = bool(os.environ.get("BARTENDRO_SIMULATE_NETWORK", ""))

_SIM_NETWORKS = [
    {"ssid": "Kitchen", "signal": 92, "secure": True},
    {"ssid": "Kitchen-5G", "signal": 78, "secure": True},
    {"ssid": "Neighbour's Wifi", "signal": 44, "secure": True},
    {"ssid": "Cafe Guest", "signal": 31, "secure": False},
]

_sim_state = {"mode": MODE_AP, "ssid": "bartendro", "ip": AP_IP}


class NetworkError(Exception):
    pass


def _set_state(**kw):
    with _state_lock:
        _state.update(kw)


def last_result():
    with _state_lock:
        return dict(_state)


def _nmcli(*args, **kwargs):
    """Run nmcli. Returns (returncode, stdout, stderr); never raises on rc != 0."""

    timeout = kwargs.pop("timeout", 30)
    cmd = ["nmcli"] + list(args)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise NetworkError("nmcli not found -- NetworkManager is not installed")
    except subprocess.TimeoutExpired:
        return 1, "", "timed out: %s" % " ".join(cmd)
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def _check(*args, **kwargs):
    rc, out, err = _nmcli(*args, **kwargs)
    if rc != 0:
        raise NetworkError(err or "nmcli failed: %s" % " ".join(args))
    return out


def _split_terse(line):
    """Split an `nmcli -t` row on unescaped colons.

    SSIDs may legitimately contain ':', which nmcli escapes as '\\:'. A plain
    split() would tear those rows apart, so walk the string instead.
    """

    fields = []
    current = []
    escaped = False
    for ch in line:
        if escaped:
            current.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == ":":
            fields.append("".join(current))
            current = []
        else:
            current.append(ch)
    fields.append("".join(current))
    return fields


def nmcli_available():
    """Is NetworkManager usable here at all."""

    try:
        rc, _, _ = _nmcli("--version", timeout=10)
    except NetworkError:
        return False
    return rc == 0


def wifi_device():
    """Name of the first wifi interface, or None if the box has no radio.

    Returns None rather than raising when NetworkManager is missing entirely,
    so status() can report the situation instead of failing the request. That
    is the normal case on a dev laptop running the server software-only.
    """

    try:
        rc, out, _ = _nmcli("-t", "-f", "DEVICE,TYPE", "device")
    except NetworkError:
        return None
    if rc != 0:
        return None
    for line in out.splitlines():
        parts = _split_terse(line)
        if len(parts) >= 2 and parts[1] == "wifi":
            return parts[0]
    return None


def _device_field(dev, field):
    rc, out, _ = _nmcli("-t", "-f", field, "device", "show", dev)
    if rc != 0:
        return ""
    for line in out.splitlines():
        parts = _split_terse(line)
        if len(parts) >= 2 and parts[0].startswith(field.split(".")[0]):
            return parts[1]
    return ""


def _state_is_connected(state):
    """Read NM's GENERAL.STATE, which looks like '100 (connected)'.

    Keys off the numeric code, not the label: a substring test for 'connected'
    also matches 'disconnected', and the label is translated on localised
    systems whereas the code is not.
    """

    code = state.split(None, 1)[0] if state else ""
    try:
        return int(code) == 100
    except ValueError:
        return False


def status():
    """Current network state, safe to call whether or not NM is healthy."""

    if simulate:
        return {
            "available": True,
            "reason": "",
            "mode": _sim_state["mode"],
            "ssid": _sim_state["ssid"],
            "ip": _sim_state["ip"],
            "connected": True,
            "device": "wlan0 (simulated)",
        }

    dev = wifi_device()
    if not dev:
        if nmcli_available():
            reason = "no wifi interface found"
        else:
            reason = "NetworkManager is not available on this machine"
        return {
            "available": False,
            "reason": reason,
            "mode": "unknown",
            "ssid": "",
            "ip": "",
            "connected": False,
            "device": "",
        }

    active = ""
    rc, out, _ = _nmcli("-t", "-f", "NAME,DEVICE", "connection", "show", "--active")
    if rc == 0:
        for line in out.splitlines():
            parts = _split_terse(line)
            if len(parts) >= 2 and parts[1] == dev:
                active = parts[0]
                break

    ip = _device_field(dev, "IP4.ADDRESS").split("/")[0]
    ssid = _device_field(dev, "GENERAL.CONNECTION")
    state = _device_field(dev, "GENERAL.STATE")

    if active == AP_CONN:
        mode = MODE_AP
    elif active == CLIENT_CONN:
        mode = MODE_CLIENT
    elif active:
        mode = MODE_CLIENT
    else:
        mode = "unknown"

    return {
        "available": True,
        "reason": "",
        "mode": mode,
        "ssid": ssid,
        "ip": ip,
        "connected": _state_is_connected(state),
        "device": dev,
    }


def scan():
    """Visible networks, strongest first, deduplicated by SSID."""

    if simulate:
        time.sleep(1)  # so the scanning spinner is actually visible
        return list(_SIM_NETWORKS)

    dev = wifi_device()
    if not dev:
        raise NetworkError("no wifi interface found")

    rc, out, err = _nmcli("-t", "-f", "SSID,SIGNAL,SECURITY",
                          "device", "wifi", "list", "--rescan", "yes",
                          timeout=45)
    if rc != 0:
        raise NetworkError(err or "scan failed")

    seen = {}
    for line in out.splitlines():
        parts = _split_terse(line)
        if len(parts) < 3:
            continue
        ssid = parts[0].strip()
        if not ssid:
            # Hidden networks come back blank and cannot be picked from a list.
            continue
        try:
            signal = int(parts[1])
        except ValueError:
            signal = 0
        security = parts[2].strip()
        # The same SSID shows up once per band/BSSID; keep the strongest.
        if ssid not in seen or signal > seen[ssid]["signal"]:
            seen[ssid] = {
                "ssid": ssid,
                "signal": signal,
                "secure": bool(security and security != "--"),
            }

    return sorted(seen.values(), key=lambda n: n["signal"], reverse=True)


def _delete_conn(name):
    _nmcli("connection", "delete", name)


def _ensure_ap_profile(ssid, psk):
    """(Re)create the hotspot profile. Recreated each time so option edits stick."""

    dev = wifi_device()
    if not dev:
        raise NetworkError("no wifi interface found")

    _delete_conn(AP_CONN)

    _check("connection", "add",
           "type", "wifi",
           "ifname", dev,
           "con-name", AP_CONN,
           "autoconnect", "yes",
           "ssid", ssid)

    args = ["connection", "modify", AP_CONN,
            "802-11-wireless.mode", "ap",
            "802-11-wireless.band", "bg",
            "ipv4.method", "shared",
            "ipv4.addresses", AP_CIDR,
            # Lowest priority, so a working client profile always wins on boot.
            "connection.autoconnect-priority", "0"]
    _check(*args)

    if psk:
        # NM rejects a PSK under 8 characters outright; a silently-open AP that
        # the operator believes is protected is worse than a clear error.
        if len(psk) < 8:
            raise NetworkError("AP password must be at least 8 characters")
        _check("connection", "modify", AP_CONN,
               "wifi-sec.key-mgmt", "wpa-psk",
               "wifi-sec.psk", psk)
    # No else: the profile was just recreated, so it has no security section
    # and is already open. Blanking key-mgmt to say so is how it used to be
    # done, and newer NetworkManager answers it by adding an empty security
    # section and refusing it -- "key-mgmt: property is missing".


def _ensure_client_profile(ssid, psk, hidden=False):
    dev = wifi_device()
    if not dev:
        raise NetworkError("no wifi interface found")

    _delete_conn(CLIENT_CONN)

    _check("connection", "add",
           "type", "wifi",
           "ifname", dev,
           "con-name", CLIENT_CONN,
           "autoconnect", "yes",
           "ssid", ssid)

    _check("connection", "modify", CLIENT_CONN,
           "802-11-wireless.mode", "infrastructure",
           "ipv4.method", "auto",
           "connection.autoconnect-priority", "10")

    if hidden:
        _check("connection", "modify", CLIENT_CONN, "802-11-wireless.hidden", "yes")

    if psk:
        _check("connection", "modify", CLIENT_CONN,
               "wifi-sec.key-mgmt", "wpa-psk",
               "wifi-sec.psk", psk)


def _wait_for_ip(timeout):
    """Poll until the wifi device has an IPv4 lease. True if it got one."""

    dev = wifi_device()
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(POLL_INTERVAL)
        if not dev:
            dev = wifi_device()
            continue
        addr = _device_field(dev, "IP4.ADDRESS")
        if addr and not addr.startswith("169.254."):
            return True
    return False


def activate_ap(ssid, psk=""):
    """Bring up our own network. This is the state we fall back to."""

    _ensure_ap_profile(ssid, psk)
    _check("connection", "up", AP_CONN, timeout=60)
    log.info("Bartendro AP '%s' is up on %s", ssid, AP_IP)


def activate_client(ssid, psk, hidden=False, fallback_ap_ssid=None, fallback_ap_psk=""):
    """Join an existing network, reverting to the AP if it does not take.

    Raises NetworkError if the join failed, whether or not the fallback worked --
    the caller needs to know the machine is not where the operator asked for it.
    """

    _ensure_client_profile(ssid, psk, hidden)

    rc, _, err = _nmcli("connection", "up", CLIENT_CONN, timeout=CLIENT_TIMEOUT + 15)
    got_ip = False
    if rc == 0:
        got_ip = _wait_for_ip(CLIENT_TIMEOUT)

    if got_ip:
        # Only stop advertising our own network once the new one actually works.
        _nmcli("connection", "modify", AP_CONN, "connection.autoconnect", "no")
        log.info("Joined wifi network '%s'", ssid)
        return

    reason = err or "no IP address received from '%s'" % ssid
    log.warning("Could not join '%s' (%s) -- reverting to AP", ssid, reason)

    _delete_conn(CLIENT_CONN)
    if fallback_ap_ssid:
        try:
            activate_ap(fallback_ap_ssid, fallback_ap_psk)
        except NetworkError as e:
            log.error("Fallback to AP also failed: %s", e)
            raise NetworkError("%s; fallback to AP also failed: %s" % (reason, e))
    raise NetworkError(reason)


def _simulate_apply(mode, ssid, ap_ssid):
    """Pretend to switch networks, including the failure-and-fallback path.

    A join to an SSID that is not in the simulated scan fails the way a real one
    would, so the fallback-to-AP behaviour can be exercised off the robot.
    """

    time.sleep(3)
    if mode == MODE_CLIENT:
        known = [n["ssid"] for n in _SIM_NETWORKS]
        if ssid not in known:
            _sim_state.update({"mode": MODE_AP, "ssid": ap_ssid, "ip": AP_IP})
            raise NetworkError("no IP address received from '%s'" % ssid)
        _sim_state.update({"mode": MODE_CLIENT, "ssid": ssid, "ip": "192.168.1.57"})
    else:
        _sim_state.update({"mode": MODE_AP, "ssid": ap_ssid, "ip": AP_IP})


def apply_async(mode, ssid, psk, hidden, ap_ssid, ap_psk, on_success=None):
    """Switch modes on a background thread.

    The caller's HTTP response must reach the browser before the interface it
    arrived on goes away, so the actual work cannot happen inline.
    """

    with _state_lock:
        if _state["busy"]:
            raise NetworkError("a network change is already in progress")
        _state.update({
            "busy": True,
            "phase": "applying",
            "error": "",
            "target": ssid if mode == MODE_CLIENT else ap_ssid,
            # A failed join fell back to the hotspot; a failed hotspot did not
            # fall back to anything, and the page should not say it did.
            "mode": mode,
            "finished_at": 0,
        })

    def worker():
        try:
            if simulate:
                _simulate_apply(mode, ssid, ap_ssid)
            elif mode == MODE_CLIENT:
                activate_client(ssid, psk, hidden,
                                fallback_ap_ssid=ap_ssid, fallback_ap_psk=ap_psk)
            else:
                _nmcli("connection", "modify", AP_CONN, "connection.autoconnect", "yes")
                _delete_conn(CLIENT_CONN)
                activate_ap(ap_ssid, ap_psk)
            if on_success:
                on_success()
            _set_state(busy=False, phase="ok", error="", finished_at=int(time.time()))
        except NetworkError as e:
            _set_state(busy=False, phase="failed", error=str(e),
                       finished_at=int(time.time()))
        except Exception as e:  # a crash here must not leave the UI stuck on "applying"
            log.exception("Unexpected error applying network config")
            _set_state(busy=False, phase="failed", error=str(e),
                       finished_at=int(time.time()))

    # Daemonised: a hung nmcli should not keep the server process alive.
    threading.Thread(target=worker, name="bartendro-network", daemon=True).start()


def given_networks():
    """Wifi profiles NetworkManager holds that this module did not make.

    On a card flashed from the Bartendro image these are what Raspberry Pi
    Imager was told -- written by its first-boot hook or by cloud-init,
    depending on the release, which is why this asks NetworkManager rather
    than reading either one's files.
    """

    rc, out, _ = _nmcli("-t", "-f", "NAME,TYPE", "connection", "show")
    if rc != 0:
        return []
    names = []
    for line in out.splitlines():
        parts = _split_terse(line)
        if (len(parts) >= 2 and parts[1] == "802-11-wireless"
                and parts[0] not in (AP_CONN, CLIENT_CONN)):
            names.append(parts[0])
    return names


def apply_boot_config(options, chosen=True):
    """Reassert the configured mode at startup.

    NetworkManager persists profiles on its own, so this is belt-and-braces for
    the case where the profiles were never created -- a freshly flashed card.

    `chosen` is whether anybody has ever picked a mode on the Network page.
    Until they have, the hotspot is only a default, and a machine that was
    handed a network while its card was being flashed is given the chance to
    join that first: somebody who typed their wifi into Raspberry Pi Imager
    expects to find the machine on it, and forcing the hotspot would take down
    the one network they are looking for it on. If it does not connect within
    CLIENT_TIMEOUT, the hotspot comes up as usual, so a wrong password cannot
    strand a headless machine. Once a mode has been chosen, it is obeyed.
    """

    ap_ssid = getattr(options, "ap_ssid", "bartendro") or "bartendro"
    ap_psk = getattr(options, "ap_passwd", "") or ""
    mode = getattr(options, "wifi_mode", MODE_AP) or MODE_AP

    try:
        if not wifi_device():
            log.info("No wifi interface; skipping network setup")
            return

        current = status()
        if not chosen and mode == MODE_AP and current["mode"] != MODE_AP:
            given = given_networks()
            if given:
                if current["mode"] == MODE_CLIENT and current["connected"]:
                    log.info("Joined '%s', the network this card was given",
                             current["ssid"])
                    return
                log.info("No network mode chosen yet; trying %s before the hotspot",
                         ", ".join(given))
                if _wait_for_ip(CLIENT_TIMEOUT):
                    log.info("Joined the network this card was given")
                    return
                log.warning("The network this card was given did not connect; "
                            "bringing up the hotspot")
        if mode == MODE_CLIENT and current["mode"] == MODE_CLIENT and current["connected"]:
            log.info("Already joined '%s'", current["ssid"])
            return
        if mode == MODE_AP and current["mode"] == MODE_AP and current["connected"]:
            log.info("AP already up")
            return

        if mode == MODE_CLIENT:
            ssid = getattr(options, "wifi_ssid", "") or ""
            if not ssid:
                log.warning("wifi_mode is client but no SSID set; staying on AP")
                activate_ap(ap_ssid, ap_psk)
                return
            activate_client(ssid,
                            getattr(options, "wifi_passwd", "") or "",
                            bool(getattr(options, "wifi_hidden", False)),
                            fallback_ap_ssid=ap_ssid, fallback_ap_psk=ap_psk)
        else:
            activate_ap(ap_ssid, ap_psk)
    except NetworkError as e:
        log.error("Network setup at boot failed: %s", e)
