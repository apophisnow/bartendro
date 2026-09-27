# -*- coding: utf-8 -*-
"""The tag reader, which the Pi sees as a keyboard.

These readers type. Hold a glass against one and it sends the tag as
keystrokes and an Enter, exactly as if somebody had typed it -- which is
convenient until you remember that whatever has keyboard focus receives it.
So the device is opened directly and grabbed, and the keystrokes never reach a
console, a login prompt, or anything else.

Two halves, deliberately separable:

  Decoder   turns key events into a tag. Pure, so the whole of the awkward
            part -- shifted characters, separators, readers that send Enter
            twice -- is testable with no hardware and no root.
  Hub       hands a scan to every screen that is listening.

The reader is on the machine, and the screen that cares is a browser somewhere
else, which is the whole reason the hub exists. What the browser does with a
tag is its business: this module knows nothing about glasses or guests.
"""

import logging
import os
import queue
import threading
import time

log = logging.getLogger('bartendro')

#: Keys a reader can plausibly send. Everything else is ignored rather than
#: guessed at -- a stray keypress should not corrupt a tag.
KEYS = {}
for digit in range(10):
    KEYS['KEY_%d' % digit] = str(digit)
for code in range(ord('A'), ord('Z') + 1):
    KEYS['KEY_%s' % chr(code)] = chr(code)
#: Separators, because readers disagree about them. Kept rather than dropped
#: here so a tag arrives as the reader meant it; normalise() upstream is what
#: makes 04:A2:24:B1 and 04a224b1 one glass.
KEYS['KEY_MINUS'] = '-'
KEYS['KEY_SEMICOLON'] = ':'

TERMINATORS = ('KEY_ENTER', 'KEY_KPENTER', 'KEY_TAB')

#: A tag that has been arriving for longer than this was not one tag. Readers
#: are fast; a person at a keyboard is not, and a half-finished read that was
#: interrupted should not merge into the next one.
PARTIAL_SECONDS = 2.0

#: Nothing sane is this long. A reader stuck sending characters must not grow
#: a string without limit.
MAX_LENGTH = 64


class Decoder(object):
    """Key names in, whole tags out.

    `feed` returns a tag when one is complete and None otherwise, so a caller
    is a loop and nothing else.
    """

    def __init__(self, now=time.monotonic):
        self._now = now
        self._chars = []
        self._started = 0.0

    def feed(self, key_name, shifted=False):
        if self._chars and self._now() - self._started > PARTIAL_SECONDS:
            # Whatever that was, it was not the front of this tag.
            self._chars = []

        if key_name in TERMINATORS:
            tag = ''.join(self._chars)
            self._chars = []
            # A reader that sends Enter twice, or an Enter from a person
            # leaning on the keyboard, is not an empty scan.
            return tag or None

        char = KEYS.get(key_name)
        if char is None:
            return None
        if not self._chars:
            self._started = self._now()
        if len(self._chars) < MAX_LENGTH:
            self._chars.append(char.upper() if shifted else char)
        return None


#: The reader plugged into the machine: the one guests tap. What it reads is
#: somebody arriving, and the counter tablet answers it with a welcome.
SOURCE_READER = 'reader'
#: A tap that came in over POST /ws/scans -- a phone paired as a scanner, or
#: staff reading with the phone in their hand. Back-of-house work: entering
#: glasses, handing out bands. Never a guest arriving, so no counter tablet is
#: sent one.
SOURCE_STAFF = 'staff'


class Hub(object):
    """Fans one scan out to every screen that is listening.

    Each scan goes out as `(tag, source)`. Which screens are *sent* which
    source is decided at the stream, by who is asking; the hub hands everything
    to everybody, so one place holds the rule.

    A queue per listener rather than a shared one: a scan goes to all of them,
    and a browser that has stopped reading must not take the tag away from the
    kiosk. Bounded, so that same dead browser cannot grow without limit --
    stale scans are dropped, because the newest is the only one worth having.
    """

    def __init__(self, depth=8):
        self._depth = depth
        self._lock = threading.Lock()
        self._listeners = set()

    def subscribe(self):
        listener = queue.Queue(maxsize=self._depth)
        with self._lock:
            self._listeners.add(listener)
        return listener

    def unsubscribe(self, listener):
        with self._lock:
            self._listeners.discard(listener)

    def publish(self, tag, source=SOURCE_READER):
        """Put a scan on every listener.

        The source defaults to the reader because the reader thread is the
        caller that cannot be told otherwise -- read_forever hands over a tag
        and nothing else. Everything posted is said to be staff's by the view
        that posts it.
        """
        scan = (tag, source)
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener.put_nowait(scan)
            except queue.Full:
                # Drop the oldest and take the newest: a screen catching up
                # wants the glass in somebody's hand now, not five minutes ago.
                try:
                    listener.get_nowait()
                    listener.put_nowait(scan)
                except (queue.Empty, queue.Full):
                    pass

    @property
    def listeners(self):
        with self._lock:
            return len(self._listeners)


hub = Hub()


# --- the device -------------------------------------------------------------

#: Substrings of a reader's name, for finding it among the input devices. A
#: full path in BARTENDRO_SCANNER skips the search entirely, which is what a
#: udev rule and a stable symlink are for.
#:
#: Several, because readers do not agree on what to call themselves and plenty
#: never say "RFID" at all -- the one on the bar reports as "ARM CM0 USB HID
#: Keyboard", which is the microcontroller inside it and nothing about what it
#: does. Each is still specific enough not to match a keyboard somebody is
#: standing at, which is the thing that must not be grabbed.
DEFAULT_NAME_HINTS = ('rfid', 'nfc', 'arm cm0')

SHIFTS = ('KEY_LEFTSHIFT', 'KEY_RIGHTSHIFT')

#: What happened when the machine went looking for a reader, so the settings
#: page can say. Written once by `start` and read by /ws/tags/reader.
#:
#: Kept rather than looked up on demand because it is the *grabbed* device that
#: matters: the thread holds it for the life of the process, and a reader
#: plugged in afterwards is not being read however plainly `list_devices` can
#: see it. Saying which of those two a bar is in is most of the value here --
#: "there is a reader attached and this machine is not reading it" is the state
#: somebody needs told, and it is exactly the one a live probe would hide.
reader = {
    #: Whether `start` got as far as looking. False before the server has.
    'looked': False,
    #: Whether one was found, opened and handed to the reading thread.
    'running': False,
    #: What it calls itself, which is frequently nothing to do with NFC -- see
    #: DEFAULT_NAME_HINTS.
    'name': '',
    'path': '',
    #: Why there is none, in a sentence for somebody standing at the machine.
    'why': '',
}


def _found(device):
    reader.update(looked=True, running=True, why='',
                  name=device.name or '', path=device.path or '')


def _missing(why):
    reader.update(looked=True, running=False, why=why, name='', path='')


def attached():
    """Every input device that looks like a reader, by name, right now.

    Only for the settings page, and only to answer "is there one plugged in
    that this machine is not reading". Nothing is grabbed and nothing is read:
    that would take the device away from whoever is using it.
    """
    try:
        from evdev import InputDevice, list_devices
    except ImportError:
        return []

    out = []
    try:
        for candidate in list_devices():
            try:
                device = InputDevice(candidate)
            except Exception:  # noqa: BLE001 -- one unreadable node is not
                continue      # a reason to answer nothing about the rest
            name = (device.name or '').lower()
            if any(hint in name for hint in DEFAULT_NAME_HINTS):
                out.append({'name': device.name or '', 'path': device.path or ''})
            device.close()
    except Exception as err:  # noqa: BLE001
        log.warning("Could not list input devices: %s", err)
    return out


def find_device(name_hint=None):
    """The reader, by path or by name. None when there is nothing plugged in.

    Named rather than guessed: any keyboard would match "a device with keys on
    it", and grabbing the wrong one takes the machine's own keyboard away from
    whoever is standing at it.
    """
    from evdev import InputDevice, list_devices

    path = os.environ.get('BARTENDRO_SCANNER')
    if path:
        return InputDevice(path)

    # A hint that was asked for is the only one tried: somebody naming their
    # reader means that device and not whatever else the defaults would reach.
    given = name_hint or os.environ.get('BARTENDRO_SCANNER_NAME')
    hints = (given.lower(),) if given else DEFAULT_NAME_HINTS

    for candidate in list_devices():
        device = InputDevice(candidate)
        name = (device.name or '').lower()
        if any(hint in name for hint in hints):
            return device
        device.close()
    return None


def read_forever(device, on_scan):
    """Grab the reader and hand every completed tag to `on_scan`.

    Grabbed exclusively: these readers type, and a tag typed into a console
    login prompt is at best noise and at worst a password field.
    """
    from evdev import categorize, ecodes

    decoder = Decoder()
    shift = False

    device.grab()
    try:
        for event in device.read_loop():
            if event.type != ecodes.EV_KEY:
                continue
            key = categorize(event)
            name = key.keycode if isinstance(key.keycode, str) else key.keycode[0]

            if name in SHIFTS:
                shift = key.keystate != key.key_up
                continue
            if key.keystate != key.key_down:
                continue

            tag = decoder.feed(name, shifted=shift)
            if tag:
                on_scan(tag)
    finally:
        try:
            device.ungrab()
        except Exception:
            pass


def start(app):
    """Watch for a reader, if this machine has one.

    Never fatal. A missing reader, a missing evdev, or a device that cannot be
    grabbed all leave the machine pouring drinks exactly as before -- guests
    just have to be told apart some other way, which is what the typed-in tag
    on the welcome screen is for.
    """

    try:
        device = find_device()
    except ImportError:
        log.info("No evdev; tag reader disabled. Tags can still be typed in.")
        _missing("This machine has no evdev, so it cannot open a reader at "
                 "all. That is the ordinary state of a laptop.")
        return None
    except Exception as err:
        log.warning("Could not look for a tag reader: %s", err)
        _missing("Looking for a reader failed: %s" % err)
        return None

    if device is None:
        log.info("No tag reader found. Tags can still be typed in.")
        _missing("Nothing plugged in calls itself any of %s."
                 % ', '.join(DEFAULT_NAME_HINTS))
        return None

    log.info("Tag reader: %s on %s", device.name, device.path)
    _found(device)

    def run():
        try:
            read_forever(device, hub.publish)
        except Exception as err:
            # Unplugged mid-party, most likely. Worth a line in the log and
            # nothing more: the bar keeps working.
            log.warning("Tag reader stopped: %s", err)

    thread = threading.Thread(target=run, name='tag-reader', daemon=True)
    thread.start()
    return thread
