# -*- coding: utf-8 -*-
"""Telling a pump that is there from a port that only looks like one.

A bar with four pumps plugged in reported fifteen, every one of them OK, and
put drinks on the menu that had nothing behind them. The reason is one
constant: PACKET_ACK_OK is 0x00, and a port with nothing in it does not go
silent -- it reads as zeros. So the single byte that means "yes, I am here"
is exactly what an empty position says, every time it is asked.

The startup log said so for anyone who knew the shape of it: all fifteen ports
answered the discovery probe with `id 0`, which `_discover` ignores by name,
and then all fourteen remembered pumps "answered" their ping.
"""
import threading

from bartendro.router import driver as driver_module
from bartendro.router.driver import RouterDriver


class ZeroLine:
    """A port with nothing behind it.

    Not silence. An unterminated line reads back zeros, which is the whole
    problem -- silence would have been honest.
    """

    def __init__(self):
        self.timeout = 0.2
        self.reads = 0

    def read(self, count=1):
        self.reads += 1
        return b'\x00' * count

    def write(self, data):
        return len(data)

    def flushInput(self):
        pass

    def flushOutput(self):
        pass


def _driver(ser):
    """A driver with a port and a bus, which is all the packet layer uses."""
    driver = RouterDriver.__new__(RouterDriver)
    driver.software_only = False
    driver.ser = ser
    driver.bus = threading.RLock()
    # A packet is addressed to the pump's own id, so there has to be a map to
    # look one up in. Port 0 holds a pump; the rest are empty, as they are on
    # the machine this is about.
    driver.dispenser_ids = [0xA2] + [-1] * 14
    # Selecting a port is the multiplexer's job and needs the real board.
    driver._select = lambda dest: None
    return driver


def test_an_empty_port_passes_a_ping(monkeypatch):
    """The bug, stated as the thing that is true rather than as a complaint.

    This is not a regression test -- `ping` is still allowed to be this. It is
    here so the next person to reach for it as proof of life sees why it is
    not, without having to rediscover it on a machine full of guests.
    """
    monkeypatch.setattr(driver_module, 'HEADER_DEADLINE', 0.05)
    driver = _driver(ZeroLine())

    assert driver.ping(0) is True, 'a zero byte is PACKET_ACK_OK'


def test_an_empty_port_does_not_pass_answers(monkeypatch):
    """And the fix: make it produce a packet, which zeros cannot counterfeit.

    A reply is hunted for behind two 0xFF bytes. Zeros never supply them, so
    the read times out and the pump is written off, which is the truth.
    """
    monkeypatch.setattr(driver_module, 'HEADER_DEADLINE', 0.05)
    driver = _driver(ZeroLine())

    assert driver.answers(0) is False


def test_a_pump_that_says_its_version_is_there(monkeypatch):
    """The other half, so this cannot pass by refusing everybody."""
    driver = _driver(ZeroLine())
    driver.ask_dispenser_version = lambda dispenser: 2

    assert driver.answers(0) is True


def test_asking_leaves_the_timeout_as_it_found_it(monkeypatch):
    """The callers set a short one on purpose.

    Fifteen absent pumps cost a timeout each, so discovery drops the port to
    0.2s before the loop. `ask_dispenser_version` ends by restoring the
    default rather than what it found, so without this the first absent pump
    puts the timeout back to two seconds and the other fourteen take ten times
    as long as they should.
    """
    monkeypatch.setattr(driver_module, 'HEADER_DEADLINE', 0.05)
    ser = ZeroLine()
    ser.timeout = 0.2
    driver = _driver(ser)

    driver.answers(0)

    assert ser.timeout == 0.2


def test_software_only_says_yes_without_a_port():
    """A simulated machine has fifteen pumps and no serial port at all."""
    driver = RouterDriver.__new__(RouterDriver)
    driver.software_only = True

    assert driver.answers(0) is True


def test_both_adoption_paths_ask_for_proof():
    """Two places take a remembered id back up, and both used a ping.

    `_verify_discovered` checks the probe's own reading and
    `_adopt_remembered_dispensers` picks a pump back up after a restart. A fix
    to one of them is half a fix: an empty machine passes through whichever
    was left.
    """
    import inspect

    for name in ('_verify_discovered', '_adopt_remembered_dispensers'):
        body = inspect.getsource(getattr(RouterDriver, name))
        assert 'self.answers(' in body, '%s still trusts a ping' % name
        assert 'self.ping(' not in body, '%s still trusts a ping' % name
