# -*- coding: utf-8 -*-
"""Turning what a tag reader types into a tag.

These readers emulate a keyboard, so what arrives is keystrokes: the tag, then
Enter. All of the awkwardness -- shifted characters, separators, readers that
send Enter twice, a read that was interrupted halfway -- is in the decoder, and
the decoder needs no hardware and no root to test.
"""
import queue

from bartendro.scanner import (Decoder, Hub, MAX_LENGTH, PARTIAL_SECONDS,
                               attached, find_device)


def type_out(decoder, keys, shifted=False):
    """Press each key in turn and return whatever came out."""
    out = None
    for key in keys:
        got = decoder.feed(key, shifted=shifted)
        if got is not None:
            out = got
    return out


def keys_for(text):
    return ['KEY_%s' % ch for ch in text] + ['KEY_ENTER']


# --- reading a tag -----------------------------------------------------------

def test_a_tag_arrives_when_enter_does():
    decoder = Decoder()
    assert decoder.feed('KEY_0') is None, "nothing until the reader says so"
    assert type_out(decoder, ['KEY_4', 'KEY_A', 'KEY_ENTER']) == '04A'


def test_letters_come_through_in_either_case():
    assert type_out(Decoder(), keys_for('04A224B1')) == '04A224B1'
    assert type_out(Decoder(), keys_for('04A224B1'), shifted=True) == '04A224B1'


def test_separators_are_kept_as_the_reader_sent_them():
    """Normalising is done once, upstream, where 04:A2 and 04A2 become one
    glass. Guessing here would mean two places deciding what a tag is."""
    decoder = Decoder()
    assert type_out(decoder, ['KEY_0', 'KEY_4', 'KEY_SEMICOLON',
                              'KEY_A', 'KEY_2', 'KEY_ENTER']) == '04:A2'


def test_a_tab_ends_a_tag_too():
    """Some readers are configured to send Tab rather than Enter."""
    assert type_out(Decoder(), ['KEY_0', 'KEY_4', 'KEY_TAB']) == '04'


def test_keys_nobody_asked_for_are_ignored_rather_than_guessed_at():
    decoder = Decoder()
    assert type_out(decoder, ['KEY_0', 'KEY_F5', 'KEY_LEFTCTRL',
                              'KEY_4', 'KEY_ENTER']) == '04'


def test_a_bare_enter_is_not_an_empty_scan():
    """Readers send two, and people lean on keyboards."""
    decoder = Decoder()
    assert decoder.feed('KEY_ENTER') is None
    assert type_out(decoder, keys_for('04')) == '04'
    assert decoder.feed('KEY_ENTER') is None, "the second Enter of a pair"


def test_one_tag_does_not_run_into_the_next():
    decoder = Decoder()
    assert type_out(decoder, keys_for('0A')) == '0A'
    assert type_out(decoder, keys_for('0B')) == '0B'


def test_a_read_that_stalled_is_not_the_front_of_the_next_one():
    clock = [0.0]
    decoder = Decoder(now=lambda: clock[0])

    decoder.feed('KEY_0')
    decoder.feed('KEY_4')
    clock[0] = PARTIAL_SECONDS + 1

    # Whatever that was, it was not this tag.
    assert type_out(decoder, keys_for('0B')) == '0B'


def test_a_reader_stuck_sending_characters_is_bounded():
    decoder = Decoder()
    tag = type_out(decoder, keys_for('0' * (MAX_LENGTH * 3)))
    assert len(tag) == MAX_LENGTH


# --- handing it to the screens -----------------------------------------------

def test_every_screen_gets_the_scan():
    hub = Hub()
    kiosk, phone = hub.subscribe(), hub.subscribe()

    hub.publish('04A224B1')
    assert kiosk.get_nowait() == ('04A224B1', 'reader')
    assert phone.get_nowait() == ('04A224B1', 'reader'), "not taken by whoever read it first"


def test_a_screen_that_left_stops_being_sent_scans():
    hub = Hub()
    listener = hub.subscribe()
    hub.unsubscribe(listener)

    hub.publish('04A224B1')
    assert hub.listeners == 0
    with __import__('pytest').raises(queue.Empty):
        listener.get_nowait()


def test_a_screen_that_stopped_reading_does_not_grow_without_limit():
    """And keeps the newest tag, which is the only one worth having."""
    hub = Hub(depth=2)
    listener = hub.subscribe()

    for tag in ('01', '02', '03', '04'):
        hub.publish(tag)

    held = [listener.get_nowait() for _ in range(listener.qsize())]
    assert len(held) == 2
    assert held[-1] == ('04', 'reader')


# --- the wire between the reader and the screen ------------------------------

def test_a_scan_reaches_a_listening_screen(client):
    """The reader is on the machine; the screen is a browser somewhere else.

    Driven by publishing into the hub, which is exactly what the reader thread
    does with a decoded tag -- so this covers the whole path but the keyboard.
    """
    from bartendro import scanner

    res = client.get('/ws/scans', buffered=False)
    assert res.status_code == 200
    assert res.mimetype == 'text/event-stream'
    # nginx buffers a proxied response by default, which would hold every scan
    # until the buffer filled -- that is, until the party ended.
    assert res.headers['X-Accel-Buffering'] == 'no'

    frames = (chunk.decode() for chunk in res.response)
    assert 'event: ready' in next(frames), "connected before anybody waves a glass"

    scanner.hub.publish('04:a2:24:b1')
    frame = next(frames)
    assert frame.startswith('event: scan')
    # Normalised on the way out, so a screen never has to know that readers
    # disagree about case and separators.
    assert '"nfc_uid": "04A224B1"' in frame
    # The reader thread says nothing about where a tag came from, so the hub
    # has to: it is the one guests tap.
    assert '"source": "reader"' in frame

    res.close()


def test_a_screen_that_goes_away_stops_being_a_listener(client):
    from bartendro import scanner

    before = scanner.hub.listeners
    res = client.get('/ws/scans', buffered=False)
    next(iter(res.response))
    assert scanner.hub.listeners == before + 1

    res.close()
    assert scanner.hub.listeners == before, "or every refresh leaks a queue"


# --- finding the reader among the input devices ------------------------------

class FakeDevice(object):
    """An input device, without Linux or a reader to plug in."""

    def __init__(self, path, name):
        self.path = path
        self.name = name
        self.closed = False

    def close(self):
        self.closed = True


def plug_in(monkeypatch, *devices):
    """Stand evdev up around `devices`, and unset the overrides.

    evdev is Linux-only and opening a real device needs a real reader, so the
    module itself is the thing to fake.
    """
    import sys
    import types

    by_path = {device.path: device for device in devices}
    module = types.ModuleType('evdev')
    module.list_devices = lambda: [device.path for device in devices]
    module.InputDevice = lambda path: by_path[path]
    monkeypatch.setitem(sys.modules, 'evdev', module)

    monkeypatch.delenv('BARTENDRO_SCANNER', raising=False)
    monkeypatch.delenv('BARTENDRO_SCANNER_NAME', raising=False)
    return devices


def test_a_reader_that_never_says_rfid_is_still_found(monkeypatch):
    """The reader on the bar calls itself after the chip inside it.

    Matching only "RFID" left it sitting there typing at nobody, which looks
    from the welcome screen exactly like a broken scan.
    """
    reader, = plug_in(
        monkeypatch,
        FakeDevice('/dev/input/event0', 'ARM CM0 USB HID Keyboard'))
    assert find_device() is reader


def test_a_keyboard_somebody_is_standing_at_is_left_alone(monkeypatch):
    """Grabbing it would take the machine's own keyboard away from them."""
    keyboard, = plug_in(monkeypatch,
                        FakeDevice('/dev/input/event0', 'Dell USB Keyboard'))
    assert find_device() is None
    assert keyboard.closed, "and not left open either"


def test_the_reader_is_picked_out_from_among_other_devices(monkeypatch):
    keyboard, reader = plug_in(
        monkeypatch,
        FakeDevice('/dev/input/event0', 'Dell USB Keyboard'),
        FakeDevice('/dev/input/event1', 'Generic RFID Reader'))
    assert find_device() is reader


def test_a_named_reader_is_the_only_one_looked_for(monkeypatch):
    """Naming one means that device, not whatever the defaults would reach."""
    plug_in(monkeypatch,
            FakeDevice('/dev/input/event0', 'ARM CM0 USB HID Keyboard'))
    assert find_device('Acme Reader') is None

    monkeypatch.setenv('BARTENDRO_SCANNER_NAME', 'Acme Reader')
    assert find_device() is None


def test_a_path_skips_the_search(monkeypatch):
    """Which is what a udev rule and a stable symlink are for."""
    reader, = plug_in(monkeypatch,
                      FakeDevice('/dev/input/event0', 'nothing like a reader'))
    monkeypatch.setenv('BARTENDRO_SCANNER', '/dev/input/event0')
    assert find_device() is reader


# --- saying what the machine is reading with ---------------------------------
#
# The usual failure is silent and the usual cause is a name: a reader is a
# keyboard as far as the machine is concerned, and it is found among the input
# devices by what it calls itself. Somebody whose tags do nothing has no way to
# tell a reader that was never found from one that is found and silent, which
# is what the settings page now answers.

def test_nothing_attached_is_nothing_attached(monkeypatch):
    plug_in(monkeypatch, FakeDevice('/dev/input/event0', 'Dell USB Keyboard'))
    assert attached() == []


def test_a_reader_is_listed_whether_or_not_it_is_being_read(monkeypatch):
    """The state worth a sentence on screen: one is plugged in and this
    machine is not reading it, because the device is opened at startup and
    that was after."""
    plug_in(monkeypatch,
            FakeDevice('/dev/input/event0', 'Dell USB Keyboard'),
            FakeDevice('/dev/input/event1', 'ARM CM0 USB HID Keyboard'))

    assert [d['name'] for d in attached()] == ['ARM CM0 USB HID Keyboard']


def test_listing_never_grabs_anything(monkeypatch):
    """Taking the device away from whoever is using it would be an odd way to
    answer a question about it."""
    keyboard, reader = plug_in(
        monkeypatch,
        FakeDevice('/dev/input/event0', 'Dell USB Keyboard'),
        FakeDevice('/dev/input/event1', 'Generic NFC Reader'))

    attached()

    assert not getattr(reader, 'grabbed', False)
    assert keyboard.closed and reader.closed, "and closed again after looking"


def test_no_evdev_is_an_empty_list_rather_than_an_error(monkeypatch):
    """A laptop. The settings page still draws."""
    import sys
    monkeypatch.setitem(sys.modules, 'evdev', None)
    assert attached() == []
