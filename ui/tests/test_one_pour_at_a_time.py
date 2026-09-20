# -*- coding: utf-8 -*-
"""Two people pressing Pour, and one serial bus between them.

The machine talks to fifteen pumps down a single serial line, one packet out
and one packet back. Nothing about that is safe to do twice at once: the
second thread's reply is read by the first, the first waits for one that has
already been eaten, and both sit there holding the port.

`BartendroLock` is the only thing that stops it, and off uwsgi it used to stop
nothing -- `lock_bartendro` returned True to everybody. That was invisible for
as long as uwsgi was how this ran, because one worker and one thread serialised
the requests anyway. Under `bartendro_server.py`, which is Flask's own server
and gives every request a thread, it meant a machine that wedged the first time
two pours overlapped: eleven requests inside `make_drink` at once, and no drink
poured for four hours.

So these tests are about the case nobody can see by hand. The first two pours
in a bar are usually minutes apart.
"""
import threading
from time import sleep

import pytest

from bartendro.error import BartendroBusyError
from bartendro.global_lock import BartendroGlobalLock, BartendroLock, have_uwsgi
from bartendro.router import driver as driver_module
from bartendro.router.driver import PACKET_ACK_TIMEOUT, RouterDriver


@pytest.fixture
def guard():
    return BartendroGlobalLock()


def test_the_machine_is_not_running_under_uwsgi():
    """The premise of every test below, asserted rather than assumed.

    Both halves of `lock_bartendro` are real, and only one of them is the one
    this machine takes. If uwsgi ever comes back, these tests go on passing
    while testing the other branch -- so say which branch is under test.
    """
    assert have_uwsgi is False


# --- the lock ----------------------------------------------------------------

def test_a_second_hold_is_refused(guard):
    """The regression, in one line. This returned True twice."""
    assert guard.lock_bartendro() is True
    assert guard.lock_bartendro() is False


def test_letting_go_lets_the_next_one_in(guard):
    assert guard.lock_bartendro() is True
    assert guard.unlock_bartendro() is True
    assert guard.lock_bartendro() is True


def test_an_unlock_nobody_locked_says_so(guard):
    """False rather than an exception, which is what the uwsgi path answers."""
    assert guard.unlock_bartendro() is False


def test_a_second_thread_is_refused_too(guard):
    """The case that matters, and the one a single-threaded test cannot see.

    Every concurrent pour is a different thread: werkzeug hands each request
    its own. A lock that only excluded the thread holding it would pass the
    test above and still let the whole bar in.
    """
    assert guard.lock_bartendro() is True

    answer = []
    asker = threading.Thread(target=lambda: answer.append(guard.lock_bartendro()))
    asker.start()
    asker.join(timeout=5)

    assert not asker.is_alive(), 'the second thread blocked instead of being refused'
    assert answer == [False]


def test_the_second_pour_is_told_the_machine_is_busy(guard):
    """What the endpoint catches, and turns into a 503."""
    with BartendroLock(guard):
        with pytest.raises(BartendroBusyError):
            with BartendroLock(guard):
                pass


def test_a_refused_hold_does_not_free_the_one_holding_it(guard):
    """The subtle half of the `with` above.

    `__exit__` runs only for a block that was entered, so the pour that was
    refused must not unlock on its way out -- or being asked twice in quick
    succession would hand the bus to whoever asked third while the first was
    still pouring.
    """
    with BartendroLock(guard):
        with pytest.raises(BartendroBusyError):
            with BartendroLock(guard):
                pass
        # Still held by the outer block, all the way to the end of it.
        assert guard.lock_bartendro() is False

    assert guard.lock_bartendro() is True


# --- what a refused pour must not take with it -------------------------------

def test_a_refused_pour_does_not_overwrite_the_one_pouring(guard, monkeypatch):
    """The bug the lock uncovered rather than caused.

    `self.recipe` is one slot on a mixer the whole machine shares. Assigned
    before the lock, the pour that gets turned away still overwrites the
    recipe of the pour that turned it away -- so a drink that poured perfectly
    finished by reading a Drink belonging to a request that had already
    returned 503, whose database session had gone with it. Two of those in the
    log, both a correct pour reported as a 500 and never written down.
    """
    from bartendro import app
    from bartendro.mixer import Mixer

    monkeypatch.setattr(app, 'globals', guard, raising=False)

    bot = Mixer.__new__(Mixer)
    bot.recipe = None
    seen = []

    def pouring(event):
        # Mid-pour, a second request arrives and is refused.
        with pytest.raises(BartendroBusyError):
            bot.make_drink('the second drink', {})
        seen.append(bot.recipe.drink)

    bot.do_event = pouring
    bot.make_drink('the drink being poured', {})

    assert seen == ['the drink being poured']


# --- and the read that would not end -----------------------------------------

class TalkativeSerial:
    """A line with something on it that is never a packet header.

    What a second writer looks like from the reading end: bytes keep arriving,
    none of them start a packet. The stop after `patience` reads is so the test
    fails rather than hanging if the deadline it is testing goes away.

    A byte takes a moment, because the deadline is a clock and a port that
    answers instantly would outrun it -- 9600 baud is about a millisecond a
    byte, which is also what keeps `patience` reads from being a long wait.
    """

    def __init__(self, patience=2000):
        self.reads = 0
        self.patience = patience

    def read(self, count=1):
        self.reads += 1
        if self.reads > self.patience:
            return b''
        sleep(0.001)
        return b'\x00' * count

    def write(self, data):
        return len(data)


def _reader(ser):
    """A driver with nothing but a port, which is all `_receive_packet` uses."""
    driver = RouterDriver.__new__(RouterDriver)
    driver.software_only = False
    driver.ser = ser
    return driver


def test_a_talkative_bus_does_not_hang_the_reader(monkeypatch):
    """The hang itself: `while True` over a line that never goes quiet.

    The loop ended on a read that came back empty, which is the port's own
    timeout doing the work -- a bound only while nothing else is talking. This
    is the thread that was found holding the bus with ten pours queued behind
    it.

    Two bounds now, tested apart so that removing either is a failure. This
    one is the wall clock, with the byte budget put out of reach.
    """
    monkeypatch.setattr(driver_module, 'HEADER_DEADLINE', 0.05)
    monkeypatch.setattr(driver_module, 'MAX_HEADER_SCAN', 100000)
    ser = TalkativeSerial()

    ack, packet = _reader(ser)._receive_packet(quiet=True)

    assert ack == PACKET_ACK_TIMEOUT
    assert packet == ""
    # It really was reading, rather than giving up before it started.
    assert ser.reads > 1
    assert ser.reads <= ser.patience, 'the deadline never fired'


def test_the_hunt_gives_up_after_a_sensible_number_of_bytes(monkeypatch):
    """And the everyday bound, which is what decides how long a start takes.

    An empty port reads as zeros rather than as silence, so looking for a pump
    at one scans until something stops it. Waiting out the deadline for each
    of fourteen empty ports, three times each, is three minutes before the
    machine will speak to anybody.
    """
    monkeypatch.setattr(driver_module, 'HEADER_DEADLINE', 3600)
    monkeypatch.setattr(driver_module, 'MAX_HEADER_SCAN', 20)
    ser = TalkativeSerial()

    ack, _ = _reader(ser)._receive_packet(quiet=True)

    assert ack == PACKET_ACK_TIMEOUT
    assert ser.reads == 20


def test_a_quiet_line_still_answers_on_the_first_read(monkeypatch):
    """The everyday path, unchanged: nothing there, so nothing to wait for."""
    monkeypatch.setattr(driver_module, 'HEADER_DEADLINE', 5)

    class Silent(TalkativeSerial):
        def read(self, count=1):
            self.reads += 1
            return b''

    ser = Silent()
    ack, _ = _reader(ser)._receive_packet(quiet=True)

    assert ack == PACKET_ACK_TIMEOUT
    assert ser.reads == 1
