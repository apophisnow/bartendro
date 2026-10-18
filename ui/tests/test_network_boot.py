# -*- coding: utf-8 -*-
"""What a machine does with its wifi when it starts.

A card flashed from the Bartendro image may have been handed a network in
Raspberry Pi Imager. Until somebody picks a mode on the Network page, the
hotspot is only a default: the machine tries the network it was given, and
falls back to the hotspot if that does not connect, so a mistyped password
still leaves it reachable. A mode somebody chose is obeyed as it always was.

NetworkManager is replaced by stubs throughout -- what is under test is the
decision, not nmcli.
"""
import pytest

from bartendro import network


class Options(object):
    wifi_mode = network.MODE_AP
    ap_ssid = "bartendro"
    ap_passwd = ""


@pytest.fixture
def radio(monkeypatch):
    """A wifi device, nothing up yet, and a record of what was done to it."""
    done = []
    state = {"status": {"mode": "unknown", "connected": False, "ssid": ""},
             "given": [], "joins": False}
    monkeypatch.setattr(network, "wifi_device", lambda: "wlan0")
    monkeypatch.setattr(network, "status", lambda: dict(state["status"]))
    monkeypatch.setattr(network, "given_networks", lambda: list(state["given"]))
    monkeypatch.setattr(network, "_wait_for_ip", lambda timeout: state["joins"])
    monkeypatch.setattr(network, "activate_ap",
                        lambda ssid, psk="": done.append(("hotspot", ssid)))
    monkeypatch.setattr(network, "activate_client",
                        lambda *a, **k: done.append(("client", a[0])))
    state["done"] = done
    return state


def test_a_fresh_machine_with_no_network_given_is_a_hotspot(radio):
    network.apply_boot_config(Options(), chosen=False)
    assert radio["done"] == [("hotspot", "bartendro")]


def test_a_fresh_machine_joins_the_network_it_was_given(radio):
    radio["given"] = ["preconfigured"]
    radio["joins"] = True
    network.apply_boot_config(Options(), chosen=False)
    assert radio["done"] == [], "the hotspot would take the given network down"


def test_one_already_on_it_is_left_there(radio):
    radio["given"] = ["preconfigured"]
    radio["status"] = {"mode": network.MODE_CLIENT, "connected": True,
                       "ssid": "Kitchen"}
    network.apply_boot_config(Options(), chosen=False)
    assert radio["done"] == []


def test_a_given_network_that_will_not_connect_falls_back_to_the_hotspot(radio):
    """The mistyped password in Imager: a headless machine must stay reachable."""
    radio["given"] = ["preconfigured"]
    radio["joins"] = False
    network.apply_boot_config(Options(), chosen=False)
    assert radio["done"] == [("hotspot", "bartendro")]


@pytest.fixture
def nmcli(monkeypatch):
    """Every nmcli call the profile code makes, each answered as a success."""
    calls = []
    monkeypatch.setattr(network, "wifi_device", lambda: "wlan0")
    monkeypatch.setattr(network, "_nmcli",
                        lambda *a, **k: calls.append(a) or (0, "", ""))
    return calls


def test_an_open_hotspot_says_nothing_about_security(nmcli):
    """Blanking key-mgmt is what newer NetworkManager refuses outright. A
    recreated profile is open already, so there is nothing to say."""
    network._ensure_ap_profile("bartendro", "")
    assert not [c for c in nmcli if any(str(a).startswith("wifi-sec") for a in c)]


def test_a_hotspot_with_a_password_is_wpa(nmcli):
    network._ensure_ap_profile("bartendro", "correct horse")
    assert ("connection", "modify", network.AP_CONN,
            "wifi-sec.key-mgmt", "wpa-psk",
            "wifi-sec.psk", "correct horse") in nmcli


def test_a_chosen_hotspot_is_a_hotspot_whatever_else_is_saved(radio):
    """Somebody picked it on the Network page. That beats a profile left over
    from the day the card was flashed."""
    radio["given"] = ["preconfigured"]
    radio["joins"] = True
    network.apply_boot_config(Options(), chosen=True)
    assert radio["done"] == [("hotspot", "bartendro")]
