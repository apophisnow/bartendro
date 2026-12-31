import collections
import json
import logging
import os
import threading
from contextlib import contextmanager
from time import monotonic, sleep, time
import serial
from struct import pack, unpack
from . import pack7
from . import dispenser_select
from bartendro.error import SerialIOError

DISPENSER_DEFAULT_VERSION = 2
DISPENSER_DEFAULT_VERSION_SOFTWARE_ONLY = 3

BAUD_RATE = 9600
DEFAULT_TIMEOUT = 2  # in seconds

#: How long to hunt for a packet header before giving up, in seconds.
#:
#: The port's own timeout is what ends the search in `_receive_packet`: it
#: reads a byte at a time looking for two 0xFF in a row, and stops when a read
#: comes back empty. That bounds it only while the line goes quiet. A bus with
#: a second writer on it never does -- every read returns a byte, none of them
#: the header it is waiting for -- and the loop then runs until the machine is
#: restarted, holding the bus lock the whole time.
#:
#: Generous against DEFAULT_TIMEOUT, because this is the backstop and not the
#: everyday path: an ordinary silent line still answers in one read.
HEADER_DEADLINE = 5

#: How many bytes to scan for a packet header before giving up.
#:
#: The deadline above is the backstop against a line that never goes quiet.
#: This is the everyday bound, and it is the one that matters for how long a
#: machine takes to start: an empty port reads as zeros rather than as
#: silence, so looking for a pump there scans until something stops it. Five
#: seconds of that, three times, for each of fourteen empty ports is three
#: minutes of staring at a blank screen.
#:
#: A packet is twelve bytes and a reply follows its question immediately, so
#: anything this far behind it is not coming. At 9600 baud this is about a
#: quarter of a second.
MAX_HEADER_SCAN = 256

# How long to wait after pulsing the reset line before asking who is there.
# The boards have to be handed addresses down the chain first, and a restart
# does not get the head start a cold boot does -- so this tries again, and
# waits longer, rather than reporting an empty machine.
DISCOVERY_SETTLE = (0.5, 2.0, 5.0)

MAX_DISPENSERS = 15

# Where the port -> pump id map is remembered between runs. Every dispenser
# keeps its own id in EEPROM, so the map is a fact about how the machine is
# plumbed rather than a guess, and it stays true until somebody re-plugs a
# pump. Overridable so a test never writes next to the real one.
DISPENSER_MAP_FILE = os.environ.get('BARTENDRO_DISPENSER_MAP', 'dispensers.json')

# How many times a remembered pump is asked before it is written off.
ADOPT_PING_TRIES = 3

# How many times the direction is sent before it is taken as unheard. The same
# noisy line the adopt ping allows for, and this is the packet that least
# tolerates being dropped: a board keeps the last direction it was given, so a
# lost one does not leave a pump undecided -- it leaves it pointing whichever
# way it was pointing before, which `off` deliberately sets to forwards.
SET_DIRECTION_TRIES = 3

# Stand-in readings for software-only mode. The sensor reads HIGHER the more
# liquid there is -- check_levels() calls it out at `level <= out` and low at
# `level <= low` -- so low sits above out, and a healthy bottle reads above
# both. These mirror the dispenser firmware's own defaults
# (DEFAULT_LIQUID_LOW_THRESHOLD 140, DEFAULT_LIQUID_OUT_THRESHOLD 90) rather
# than being invented, so simulated hardware behaves like the real thing.
SIMULATED_LEVEL_FULL = 200
SIMULATED_LEVEL_LOW = 140
SIMULATED_LEVEL_OUT = 90
SHOT_TICKS = 20

RAW_PACKET_SIZE = 10
PACKET_SIZE = 8

PACKET_ACK_OK = 0
PACKET_CRC_FAIL = 1
PACKET_ACK_TIMEOUT = 2
PACKET_ACK_INVALID = 3
PACKET_ACK_INVALID_HEADER = 4
PACKET_ACK_HEADER_IN_PACKET = 5
PACKET_ACK_CRC_FAIL = 6

PACKET_PING = 3
PACKET_SET_MOTOR_SPEED = 4
PACKET_TICK_DISPENSE = 5
PACKET_TIME_DISPENSE = 6
PACKET_LED_OFF = 7
PACKET_LED_IDLE = 8
PACKET_LED_DISPENSE = 9
PACKET_LED_DRINK_DONE = 10
PACKET_IS_DISPENSING = 11
PACKET_LIQUID_LEVEL = 12
PACKET_UPDATE_LIQUID_LEVEL = 13
PACKET_ID_CONFLICT = 14
PACKET_LED_CLEAN = 15
PACKET_SET_CS_THRESHOLD = 16
PACKET_SAVED_TICK_COUNT = 17
PACKET_RESET_SAVED_TICK_COUNT = 18
PACKET_GET_LIQUID_THRESHOLDS = 19
PACKET_SET_LIQUID_THRESHOLDS = 20
PACKET_FLUSH_SAVED_TICK_COUNT = 21
PACKET_TICK_SPEED_DISPENSE = 22
# The dispenser's five animation slots, and the arena they share. Both are per
# board: every pump has its own, so fifteen of them do not compete.
MAX_LED_PATTERNS = 5
MAX_PATTERN_SEGMENTS = 32
LED_PATTERN_IDLE = 0
LED_PATTERN_DISPENSE = 1

# How long a segment holds, in animation ticks. 255 is the firmware's "not
# started" marker, so it must stay below that.
IDLE_STEPS = 100
BREATHE_STEPS = 20
# How far down a breath dims, as a percentage of the colour.
DISPENSE_DIM = 30

# A pump in trouble, flashing red once a second.
#
# A tick is 10.24 ms: the router toggles the sync line every 1.024 ms and the
# boards step the animation every tenth edge. A hundred ticks is a second, and
# these four segments are 49 + 1 + 49 + 1 of them, half red and half dark.
#
# The zero-length segments are what make it a flash rather than a fade. A
# segment interpolates from its own colour towards the next one over its own
# length, so red followed by black is a slow dim. Red, red-for-no-time, black
# jumps instead, which is what somebody across a room can actually read.
# How many times to insist on closing a pattern definition. See
# _finish_pattern: a definition left open costs the pump every later colour.
PATTERN_FINISH_TRIES = 3

ERROR_STEPS = 49
ERROR_FLASH = [((255, 0, 0), ERROR_STEPS), ((255, 0, 0), 0),
               ((0, 0, 0), ERROR_STEPS), ((0, 0, 0), 0)]

# The two animations the firmware ships with, copied from led.c so a pump can
# be put back the way it came. There is no packet that says "forget what I told
# you" -- a definition replaces what is in the slot and the originals are only
# reachable again through a power cycle -- so putting one back means sending it
# back. Only the two slots a colour overwrites: the rest are never touched.
STOCK_IDLE = [((255, 0, 0), 100), ((0, 255, 0), 100), ((0, 0, 255), 100)]
STOCK_DISPENSE = [((255, 0, 0), 50), ((0, 0, 255), 50)]

PACKET_PATTERN_DEFINE = 23
PACKET_PATTERN_ADD_SEGMENT = 24
PACKET_PATTERN_FINISH = 25
PACKET_SET_MOTOR_DIRECTION = 26
PACKET_GET_VERSION = 27
PACKET_COMM_TEST = 0xFE

DEST_BROADCAST = 0xFF

MOTOR_DIRECTION_FORWARD = 1
MOTOR_DIRECTION_BACKWARD = 0

LED_PATTERN_IDLE = 0
LED_PATTERN_DISPENSE = 1
LED_PATTERN_DRINK_DONE = 2
LED_PATTERN_CLEAN = 3
LED_PATTERN_CURRENT_SENSE = 4

MOTOR_DIRECTION_FORWARD = 1
MOTOR_DIRECTION_BACKWARD = 0

log = logging.getLogger('bartendro')

# What a pump can be asked to show besides a colour of its own.
#: Flashing red: the machine has given up on this pump.
ERROR = 'error'
#: The animations the firmware came with, for a pump nobody has chosen a
#: colour for.
STOCK = 'stock'

# "This pump is in a state nobody can name", which neither of the above can
# stand for: it compares equal to nothing, so it always provokes a resend.
_NOTHING = object()


def crc16_update(crc, a):
    crc ^= a
    for i in range(0, 8):
        if crc & 1:
            crc = (crc >> 1) ^ 0xA001
        else:
            crc = (crc >> 1)
    return crc


class RouterDriver(object):
    '''This object interacts with the bartendro router controller.'''

    def __init__(self, device, software_only):
        self.device = device
        self.ser = None
        self.msg = ""
        self.ret = 0
        self.software_only = software_only
        self.dispenser_select = None
        self.dispenser_version = DISPENSER_DEFAULT_VERSION
        self.startup_log = ""
        self.debug_levels = [200, 180, 120]

        # The id each dispenser answered discovery with, kept at the index of
        # the port it is plugged into: dispenser_ids[3] belongs to the fourth
        # pump in the chain, and is -1 when that port holds nothing.
        #
        # Indexing by port is the whole point. A dispenser used to be recorded
        # at its position in the discovery *results*, so one unplugged pump
        # slid every dispenser after it down a place -- and since the rest of
        # Bartendro numbers dispensers by their position in the chain, asking
        # for the fifth bottle quietly ran the sixth pump.
        self.dispenser_ids = [-1 for i in range(MAX_DISPENSERS)]

        if software_only:
            self.num_dispensers = MAX_DISPENSERS
            self.num_found = MAX_DISPENSERS
        else:
            # How many ports the machine addresses, and how many answered.
            # They differ exactly when there is a gap in the chain.
            self.num_dispensers = 0
            self.num_found = 0

        # port -> pump id from the last successful discovery, as a fallback
        # when the file cannot be written. See _remember_dispensers.
        self.remembered = {}

        # One serial line, several web requests. A packet is a write followed
        # by a read of the reply, and two of those interleaved are two corrupt
        # conversations -- which is what happened when a stop was sent while a
        # pour was polling: "invalid header" on both sides and neither getting
        # its answer. Re-entrant, because asking a question is sending a packet
        # and then reading one.
        self.bus = threading.RLock()

        # How many nested things are currently holding the sync signal down.
        # See _quiet_leds.
        self._sync_depth = 0

        # What each pump was last successfully told to show, by position: an
        # (r, g, b) tuple, ERROR, or STOCK. A pump that is not in here has not
        # been told anything since the boards were last found, and a board that
        # has just been found is showing the animations it came with -- so the
        # absence reads as STOCK rather than as "unknown". See show_dispenser.
        self.led_showing = {}

        # How much of each board's custom-segment pool has been spent. The
        # firmware hands out segments from a block of thirty-two and never
        # takes any back -- not when a pattern is redefined, not when one is
        # replaced -- so the pool is a budget for the life of a board rather
        # than the size of one animation. Tracked here because the board
        # itself will not say no: the add that does not fit is dropped, the
        # pattern is finished with fewer segments than it asked for, and a
        # pattern finished with none at all leaves the light playing whatever
        # happens to lie at that address.
        self.led_segments_used = {}

        # Positions the machine has decided are not working -- a pump stuck
        # mid-dispense, or one that stopped answering and was shut off. Kept
        # here because it is only true until the boards are power cycled, and
        # here is what notices that they have been.
        self.faulted = set()

    def get_startup_log(self):
        return self.startup_log

    def ask_dispenser_version(self, dispenser):
        """Ask one pump what firmware it is running. -1 if it will not say.

        Named apart from get_dispenser_version because it used not to be: two
        methods of the same name, and the second quietly replaced the first.
        Every caller got the cached default back, nothing ever asked the
        hardware, and the machine reported "version 2" on every startup of its
        life without a single pump having been consulted.
        """
        if self.software_only:
            return DISPENSER_DEFAULT_VERSION_SOFTWARE_ONLY
        with self.bus:
            if self._send_packet8(dispenser, PACKET_GET_VERSION, 0):
                # set a short timeout, in case its a v2 dispenser
                self.set_timeout(.1)
                ack, ver, dummy = self._receive_packet16(True)
                self.set_timeout(DEFAULT_TIMEOUT)
                if ack == PACKET_ACK_OK:
                    return ver
        return -1

    def get_dispenser_version(self):
        """What the pumps were found to be running, from the last discovery."""
        return self.dispenser_version

    def reset(self):
        """Reset the hardware. Do this if there is shit going wrong. All motors will be stopped
           and reset."""
        if self.software_only:
            return

        self.close()
        self.open()

    def count(self):
        """How many dispenser positions this machine has.

        Counted to the last port that answered, gaps included, because a
        missing pump does not renumber the ones after it. `found()` is the
        number actually answering, which is the one worth showing a person.
        """
        return self.num_dispensers

    def found(self):
        """How many dispensers actually answered."""
        return self.num_found

    def has_dispenser(self, dispenser):
        """Whether there is a pump at this position."""
        if self.software_only:
            return 0 <= dispenser < self.num_dispensers
        return 0 <= dispenser < MAX_DISPENSERS and self.dispenser_ids[dispenser] >= 0

    def set_timeout(self, timeout):
        self.ser.timeout = timeout

    def open(self):
        '''Open the serial connection to the router'''

        if self.software_only:
            return

        self._clear_startup_log()

        try:
            log.info("Opening %s" % self.device)
            self.ser = serial.Serial(self.device,
                                     BAUD_RATE,
                                     bytesize=serial.EIGHTBITS,
                                     parity=serial.PARITY_NONE,
                                     stopbits=serial.STOPBITS_ONE,
                                     timeout=.01)
        except serial.serialutil.SerialException as e:
            raise SerialIOError(e)

        log.info("Done.\n")

        from . import status_led
        self.status = status_led.StatusLED(self.software_only)
        self.status.set_color(0, 0, 1)

        self.dispenser_select = dispenser_select.DispenserSelect(MAX_DISPENSERS, self.software_only)
        self.dispenser_select.open()

        # Tried more than once, waiting longer each time.
        #
        # A dispenser answers the discovery probe only until it is told to stop
        # -- the 0xFF at the end of this method -- after which it works
        # normally and says nothing. Coming back requires the boards to power
        # on again; the router's reset command does not bring them back, and
        # waiting longer does not either. Retrying is still worth it for a
        # cold boot that is merely slow, but it is not a cure.
        for attempt, settle in enumerate(DISCOVERY_SETTLE, start=1):
            self.dispenser_select.reset()
            sleep(settle)

            # This primes the communication line.
            self.ser.write(b'\xaa\xaa\xaa')
            sleep(.001)

            log.info("Discovering dispensers")
            self._discover()
            if self.num_found:
                break
            if attempt < len(DISCOVERY_SETTLE):
                log.warning("No dispensers answered; resetting and waiting %.1fs",
                            DISCOVERY_SETTLE[attempt])

        self._select(0)
        self._finish_discovery()

        # Always both, in this order. A port that answered is believed; every
        # other remembered port is asked whether it is still there. That
        # matters when only some of them answer -- plug a pump back in and
        # restart, and it is the only board still in its announcing window
        # while the fourteen already running say nothing. Replacing the map
        # with that one answer would throw away the rest of the machine.
        # Believe the probe only as far as the pumps themselves confirm it.
        self._verify_discovered()
        adopted = self._adopt_remembered_dispensers()
        if self.num_found:
            self._remember_dispensers()

        # A board sitting in its announcing state ignores everything until it
        # sees an 0xFF, which is what the first packet addressed to it turns
        # out to be -- so a dispenser taken back up has only just started
        # listening, and the idle pattern broadcast a moment ago went past it.
        # Without this it sits there lit the plain blue of a board that has
        # not been spoken to, which is exactly what it is not.
        if adopted:
            self.led_idle()

    def _discover(self):
        """Ask every port who is there. Fills in the ids and the counts."""
        self.dispenser_ids = [-1 for i in range(MAX_DISPENSERS)]
        self.num_dispensers = 0
        self.num_found = 0
        for port in range(MAX_DISPENSERS):
            self._log_startup("port %d:" % port)
            self.dispenser_select.select(port)
            sleep(.01)
            for _ in range(ADOPT_PING_TRIES):
                self.ser.flushInput()
                self.ser.write(b'???')
                data = self.ser.read(3)
                ll = ""
                for ch in data:
                    ll += "%02X " % ch
                if len(data) == 3: 
                    if data[0] != data[1] or data[0] != data[2]:
                        self._log_startup("  %s -- inconsistent" % ll)
                        continue

                    if data[0] == 0:
                        self._log_startup("  ignoring dispenser id 0.")
                        break

                    id = data[0]
                    self.dispenser_ids[port] = id
                    self.num_found += 1
                    self.num_dispensers = port + 1
                    self._log_startup("  %s -- Found dispenser with pump id %02X, dispenser %d" % (ll, id, port + 1))
                    break
                elif len(data) > 1:
                    self._log_startup("  %s -- Did not receive 3 characters back. Trying again." % ll)
                    sleep(.5)
                else:
                    break

    def _finish_discovery(self):
        """Settle the bus, sort out any id clash, and let the lights come up.

        The 0xFF here is what takes every dispenser out of the mode where it
        answers the discovery probe, which is why finding them again needs the
        reset line rather than simply asking twice.
        """
        self.set_timeout(DEFAULT_TIMEOUT)
        self.ser.write(b'\xff')
        self.ser.flush()

        duplicate_ids = [x for x, y in list(collections.Counter(self.dispenser_ids).items()) if y > 1]
        if len(duplicate_ids):
            for dup in duplicate_ids:
                if dup == -1:
                    continue
                self._log_startup("ERROR: Dispenser id conflict!\n")
                sent = False
                for i, d in enumerate(self.dispenser_ids):
                    if d == dup:
                        if not sent:
                            self._send_packet8(i, PACKET_ID_CONFLICT, 0)
                            sent = True
                        self._log_startup("  dispenser %d has id %d\n" % (i + 1, d))
                        self.dispenser_ids[i] = -1
                        self.num_found -= 1

        # Boards that have just been through discovery have been through a
        # power cycle or a reset, so they have forgotten both their colours and
        # whatever was wrong with them -- and have their segment pool back.
        self.led_showing = {}
        self.led_segments_used = {}
        self.faulted = set()

        # The first pump that actually answered, rather than position one --
        # which on a chain with a gap at the front is a port with nothing
        # behind it, and asking it can only ever time out.
        first = next((i for i in range(self.num_dispensers) if self.has_dispenser(i)), None)
        self.dispenser_version = DISPENSER_DEFAULT_VERSION if first is None \
            else self.ask_dispenser_version(first)
        if self.dispenser_version < 0:
            log.warning("Dispenser %d would not say what firmware it runs; "
                        "assuming version %d." % (first + 1, DISPENSER_DEFAULT_VERSION))
            self.dispenser_version = DISPENSER_DEFAULT_VERSION
        else:
            self.status.swap_blue_green()
            log.info("Dispensers are running firmware version %d. (Asked dispenser %d.)"
                     % (self.dispenser_version, (first or 0) + 1))

        self.led_idle()

    def _verify_discovered(self):
        """Check each id the probe read is really that pump's id.

        The probe asks a port who is there and believes any answer that comes
        back the same three times running. On a marginal cable that is not
        enough: one port here reported a clean, repeatable id that no pump
        would answer to, so the machine counted a dispenser it could not
        address -- offering drinks it then had no way to pour.

        A packet is only acknowledged by the board whose id it carries, so
        asking is conclusive. A reading that cannot be confirmed is dropped,
        which leaves the port for the remembered map to fill in from a boot
        that read it properly.
        """
        if not self.num_found:
            return

        self.set_timeout(.2)
        for port in range(MAX_DISPENSERS):
            pump_id = self.dispenser_ids[port]
            if pump_id < 0:
                continue
            if any(self.answers(port) for _ in range(ADOPT_PING_TRIES)):
                continue
            log.warning("Dispenser %d answered the probe with id %02X but will not "
                        "answer to it. Treating that reading as noise.",
                        port + 1, pump_id)
            self._log_startup("  dispenser %d: id %02X could not be confirmed\n"
                              % (port + 1, pump_id))
            self.dispenser_ids[port] = -1
            self.num_found -= 1
        self.set_timeout(DEFAULT_TIMEOUT)
        self._recount()

    def _recount(self):
        """Re-derive the addressable span from the ids that are left."""
        self.num_dispensers = 0
        for port in range(MAX_DISPENSERS):
            if self.dispenser_ids[port] >= 0:
                self.num_dispensers = port + 1

    def _remember_dispensers(self):
        """Write down which pump is on which port.

        Discovery is the only way to *learn* this, and it can only be run in
        the short window after the boards power on. Writing it down is what
        makes a restart possible without one.
        """
        found = dict(self.remembered)
        found.update({str(port): pump_id
                      for port, pump_id in enumerate(self.dispenser_ids) if pump_id >= 0})
        # Held in memory too, so a machine whose disk will not take the file
        # still survives a Reset.
        self.remembered = found
        try:
            with open(DISPENSER_MAP_FILE, 'w') as fp:
                json.dump({'version': 1, 'ids': found}, fp)
        except (IOError, OSError) as e:
            log.warning("Could not remember the dispenser map: %s", e)

    def _adopt_remembered_dispensers(self):
        """Take back up a machine that has stopped announcing itself.

        Returns how many were taken back up.

        A dispenser answers the discovery probe only between powering on and
        being told to stop, so the second start of a session finds an empty
        machine however long it waits -- while every pump is sitting there
        working. Their ids live in EEPROM and do not change, so the map from
        the last run is still true and can simply be picked up again.

        Nothing is taken on trust. A dispenser replies to a packet only when
        the id in it is its own, so pinging each remembered port either proves
        that pump is still there or says plainly that it is not.
        """
        ids = None
        try:
            with open(DISPENSER_MAP_FILE) as fp:
                saved = json.load(fp)
            if saved.get('version') == 1:
                ids = saved.get('ids')
        except (IOError, OSError):
            pass
        except ValueError as e:
            log.warning("The remembered dispenser map is unreadable: %s", e)
        if not ids:
            ids = self.remembered
        if not ids:
            return 0
        # Held for _remember_dispensers, so a port nobody could confirm this
        # time keeps the id a boot that read it properly wrote down.
        self.remembered = dict(ids)

        wanted = [(int(port), pump_id) for port, pump_id in ids.items()
                  if 0 <= int(port) < MAX_DISPENSERS and self.dispenser_ids[int(port)] < 0]
        if not wanted:
            return 0

        log.info("Checking %d dispenser%s that did not answer, against the map from "
                 "last time.", len(wanted), "" if len(wanted) == 1 else "s")
        # A pump that is not there costs a whole timeout each, and there may be
        # fifteen of them.
        self.set_timeout(.2)
        for port, pump_id in sorted(wanted):
            self.dispenser_ids[port] = pump_id
            # Asked more than once. A running motor makes the line noisy
            # enough to lose a packet, and one dropped ping used to write a
            # working pump out of the machine for the rest of the session.
            if any(self.answers(port) for _ in range(ADOPT_PING_TRIES)):
                self.num_found += 1
                self.num_dispensers = max(self.num_dispensers, port + 1)
                self._log_startup("  dispenser %d answered to its remembered id %02X\n"
                                  % (port + 1, pump_id))
            else:
                self.dispenser_ids[port] = -1
                self._log_startup("  dispenser %d did not answer to id %02X\n"
                                  % (port + 1, pump_id))
        self.set_timeout(DEFAULT_TIMEOUT)

        adopted = sum(1 for port, _ in wanted if self.dispenser_ids[port] >= 0)
        if adopted:
            log.info("%d dispensers ready, without a power cycle.", self.num_found)
        else:
            log.warning("No additional pumps recovered. Unanswered ports: %s",
                        [port + 1 for port, _ in wanted])
        return adopted

    def close(self):
        if self.software_only:
            return
        self.ser.close()
        self.ser = None
        self.status = None
        self.dispenser_select = None

    def log(self, msg):
        return
        # if self.software_only:
        #   return
        # try:
        #     t = localtime()
        #     self.cl.write("%d-%d-%d %d:%02d %s" % (t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, msg))
        #     self.cl.flush()
        # except IOError:
        #     pass

    def make_shot(self):
        if self.software_only:
            return True
        self._send_packet32(0, PACKET_TICK_DISPENSE, 90)
        return True

    def retry_missing(self):
        """One final check of known gaps after startup, never unused ports."""
        if self.software_only:
            return
        for port in range(MAX_DISPENSERS):
            if self.has_dispenser(port) or str(port) not in self.remembered:
                continue
            try:
                ok, detail = self.recover_port(port)
                log.log(logging.INFO if ok else logging.WARNING,
                        "Startup retry for pump %d: %s", port + 1, detail)
            except (OSError, SerialIOError) as exc:
                log.warning("Pump %d retry failed: %s", port + 1, exc)

    def recover_port(self, port):
        """Recheck one selected port without resetting the bus or moving motors."""
        from copy import copy
        if self.software_only or not 0 <= port < MAX_DISPENSERS:
            return False, 'No physical port to recover.'
        with self.bus:
            timeout = self.ser.timeout
            try:
                connected = self.has_dispenser(port)
                expected = self.dispenser_ids[port] if connected else self.remembered.get(str(port))
                # A newly powered board announces its ID. A running board
                # ignores '?' and must be addressed by its last known ID.
                self._select(port)
                self.set_timeout(.15)
                self.ser.flushInput()
                self.ser.write(b'???')
                data = self.ser.read(3)
                announced = (data[0] if len(data) == 3 and len(set(data)) == 1
                             and 0 < data[0] < 255 else None)
                if announced is not None:
                    if expected is not None and expected != announced:
                        return False, 'Different board detected. Check the tubing and port assignment.'
                    expected = announced
                if not isinstance(expected, int) or not 0 < expected < 255:
                    return False, 'No known ID or announcement. Check the connection and board power.'
                if any(i != port and k == expected for i, k in enumerate(self.dispenser_ids)):
                    return False, 'Duplicate board ID. Check the pump assignments.'
                # Never publish a speculative ID to menu readers. Share only
                # the locked hardware connection while checking this address.
                probe = copy(self)
                probe.dispenser_ids = list(self.dispenser_ids)
                probe.dispenser_ids[port] = expected
                if announced is not None:
                    self.ser.write(b'\xff')
                    self.ser.flush()
                for _ in range(ADOPT_PING_TRIES):
                    self.set_timeout(.2)
                    if probe.answers(port):
                        break
                else:
                    return False, 'No firmware reply. Check the cable and power, then retry.'
                running, current = probe.is_dispensing(port)
                if (running, current) != (0, 0):
                    if current == 1:
                        return False, 'Overcurrent reported. Inspect the pump before resetting.'
                    if running == 1:
                        return False, 'Still reporting a pour. Check the motor and reset the controller.'
                    return False, 'Could not confirm the motor is idle. Retry after checking the connection.'
                self.dispenser_ids[port] = expected
                self.num_found = sum(k >= 0 for k in self.dispenser_ids)
                self._recount()
                self.clear_fault(port)
                self.led_showing.pop(port, None)
                if not connected:
                    self._remember_dispensers()
                return True, 'Board %02X verified idle. %d pumps connected.' % (expected, self.num_found)
            finally:
                self.set_timeout(timeout)

    def ping(self, dispenser):
        if self.software_only:
            return True
        return self._send_packet32(dispenser, PACKET_PING, 0)

    def answers(self, dispenser):
        """Whether a pump is really at this position, proved by what it says.

        `ping` cannot prove it, and this is the whole reason this exists. A
        ping is answered by a single byte, and the byte meaning yes is
        PACKET_ACK_OK, which is 0x00. A port with nothing behind it does not
        go silent -- it reads as zeros -- so an empty position answers every
        ping it is ever given, perfectly, forever.

        That is how a machine with a handful of pumps in it reported fifteen,
        every one of them OK, and put drinks on the menu it had no way to
        pour. The startup log said so plainly if you knew to look: all fifteen
        ports answered the discovery probe with `id 0`, which `_discover`
        ignores by name, and then all fourteen remembered pumps "answered"
        their ping.

        Asking for the version instead makes the pump produce something. The
        reply is a whole packet: hunted for behind two 0xFF bytes, carrying its
        own contents, checked against a CRC over them. A line reading zeros
        cannot counterfeit one, because zeros never make the header. A pump
        that is there answers -- that is what tells the machine which firmware
        it is talking to at startup.

        The port's timeout is put back afterwards. The callers set a short one
        to keep fifteen absent pumps from costing a timeout each, and
        `ask_dispenser_version` ends by restoring the default rather than what
        it found.
        """
        if self.software_only:
            return True
        was = self.ser.timeout
        try:
            return self.ask_dispenser_version(dispenser) >= 0
        finally:
            self.set_timeout(was)

    def start(self, dispenser):
        if self.software_only:
            return True
        return self._send_packet8(dispenser, PACKET_SET_MOTOR_SPEED, 255, True)

    def set_motor_direction(self, dispenser, direction):
        """Point a pump forwards or backwards. False if it never said it heard.

        Asked more than once, like the adopt ping and for the same reason: a
        running motor makes the line noisy, and this packet was being dropped
        often enough to see -- eighteen of them in three hours on one machine.

        The answer is worth checking, and by the caller, because a board keeps
        the direction it was last given. A dropped packet does not stop the
        pump, it runs it the way it ran last time; `off` leaves that forwards,
        so a lost reverse is a pump that runs forwards when somebody asked for
        the opposite. There is nothing in the reply to tell the two apart
        afterwards, which is why the refusal belongs before the motor starts.
        """
        if self.software_only:
            return True
        for _ in range(SET_DIRECTION_TRIES):
            if self._send_packet8(dispenser, PACKET_SET_MOTOR_DIRECTION, direction):
                return True
        return False

    def stop(self, dispenser):
        if self.software_only:
            return True
        return self._send_packet8(dispenser, PACKET_SET_MOTOR_SPEED, 0)

    def emergency_stop(self, dispensers):
        """Stop these pumps, and do not take no for an answer.

        Asking politely is tried first. A board that will not answer is the
        case that matters, though -- a pump nobody can reach is a pump that
        empties a bottle onto the floor -- so the last resort is the router's
        reset line, which stops every motor in hardware whether its board is
        listening or not. The boards come back up in the state they hold
        after a power on, so the 0xFF that follows puts them back to work.

        Returns True when every pump was stopped by being asked.
        """
        if self.software_only:
            return True

        stubborn = []
        for dispenser in dispensers:
            try:
                if not self.stop(dispenser):
                    stubborn.append(dispenser)
            except Exception as e:  # noqa: BLE001 -- stopping is best effort
                log.error("Dispenser %d would not stop: %s", dispenser + 1, e)
                stubborn.append(dispenser)

        if not stubborn:
            return True

        log.error("Dispensers %s did not answer a stop. Pulsing the reset line.",
                  ", ".join(str(d + 1) for d in stubborn))
        try:
            self.dispenser_select.reset()
            # The boards restart into the mode where they announce themselves
            # and ignore packets; this is the byte that ends it.
            sleep(2.5)
            self.ser.write(b'\xff')
            self._select(0)
        except Exception as e:  # noqa: BLE001 -- there is nothing further to try
            log.error("Could not pulse the reset line: %s", e)
        return False

    def dispense_time(self, dispenser, duration):
        if self.software_only:
            return True
        return self._send_packet32(dispenser, PACKET_TIME_DISPENSE, duration)

    def dispense_ticks(self, dispenser, ticks, speed=255):
        if self.software_only:
            return True
        ret = self._send_packet16(dispenser, PACKET_TICK_SPEED_DISPENSE, ticks, speed)

        # if it fails, re-try once.
        if not ret:
            log.error("*** dispense command failed. re-trying once.")
            ret = self._send_packet16(dispenser, PACKET_TICK_SPEED_DISPENSE, ticks, speed)

        return ret

    def led_off(self):
        if self.software_only:
            return True
        self._sync(0)
        self._send_packet8(DEST_BROADCAST, PACKET_LED_OFF, 0)
        return True

    def led_idle(self):
        if self.software_only:
            return True
        self._sync(0)
        self._send_packet8(DEST_BROADCAST, PACKET_LED_IDLE, 0)
        sleep(.01)
        self._sync(1)
        return True

    def led_dispense(self):
        if self.software_only:
            return True
        self._sync(0)
        self._send_packet8(DEST_BROADCAST, PACKET_LED_DISPENSE, 0)
        sleep(.01)
        self._sync(1)
        return True

    def led_complete(self):
        if self.software_only:
            return True
        self._sync(0)
        self._send_packet8(DEST_BROADCAST, PACKET_LED_DRINK_DONE, 0)
        sleep(.01)
        self._sync(1)
        return True

    def led_clean(self):
        if self.software_only:
            return True
        self._sync(0)
        self._send_packet8(DEST_BROADCAST, PACKET_LED_CLEAN, 0)
        sleep(.01)
        self._sync(1)
        return True

    def led_error(self):
        if self.software_only:
            return True
        self._sync(0)
        self._send_packet8(DEST_BROADCAST, PACKET_LED_CLEAN, 0)
        sleep(.01)
        self._sync(1)
        return True

    def comm_test(self):
        self._sync(0)
        return self._send_packet8(0, PACKET_COMM_TEST, 0)

    def is_dispensing(self, dispenser):
        """
        Returns a tuple of (dispensing, is_over_current) 
        """

        if self.software_only:
            return (False, False)

        # Sometimes the motors can interfere with communications.
        # In such cases, assume the motor is still running and 
        # then assume the caller will again to see if it is still running
        with self.bus:
            self.set_timeout(.1)
            ret = self._send_packet8(dispenser, PACKET_IS_DISPENSING, 0)
            self.set_timeout(DEFAULT_TIMEOUT)
            if ret:
                ack, value0, value1 = self._receive_packet8_2()
                if ack == PACKET_ACK_OK:
                    return (value0, value1)
                return (-1, -1)
        # "I could not ask" is not "yes, still pouring", and answering the
        # second when the first is true is how a pour became endless: every
        # attempt failed, every failure was read as the pump still working,
        # and the loop waited for an answer that was never coming while the
        # motor ran. -1 says the question went unanswered, which the caller
        # can count.
        return (-1, -1)

    def update_liquid_levels(self):
        if self.software_only:
            return True
        return self._send_packet8(DEST_BROADCAST, PACKET_UPDATE_LIQUID_LEVEL, 0)

    def get_liquid_level(self, dispenser):
        if self.software_only:
            return SIMULATED_LEVEL_FULL
        with self.bus:
            if self._send_packet8(dispenser, PACKET_LIQUID_LEVEL, 0):
                ack, value, dummy = self._receive_packet16()
                if ack == PACKET_ACK_OK:
                    return value
        return -1

    def get_liquid_level_thresholds(self, dispenser):
        if self.software_only:
            # Must be a (low, out) pair: every caller unpacks two values, and
            # returning a bool here raised TypeError the moment anything asked
            # for thresholds on a machine with no router board.
            return (SIMULATED_LEVEL_LOW, SIMULATED_LEVEL_OUT)
        with self.bus:
            if self._send_packet8(dispenser, PACKET_GET_LIQUID_THRESHOLDS, 0):
                ack, low, out = self._receive_packet16()
                if ack == PACKET_ACK_OK:
                    return (low, out)
        return (-1, -1)

    def set_liquid_level_thresholds(self, dispenser, low, out):
        if self.software_only:
            return True
        return self._send_packet16(dispenser, PACKET_SET_LIQUID_THRESHOLDS, low, out)

    def set_status_color(self, red, green, blue):
        if self.software_only:
            return
        if not self.status: 
            return
        self.status.set_color(red, green, blue)

    def get_saved_tick_count(self, dispenser):
        if self.software_only:
            return True
        with self.bus:
            if self._send_packet8(dispenser, PACKET_SAVED_TICK_COUNT, 0):
                ack, ticks, dummy = self._receive_packet16()
                if ack == PACKET_ACK_OK:
                    return ticks
        return -1

    def flush_saved_tick_count(self):
        if self.software_only:
            return True
        return self._send_packet8(DEST_BROADCAST, PACKET_FLUSH_SAVED_TICK_COUNT, 0)

    def set_dispenser_color(self, dispenser, red, green, blue):
        """Give one pump a colour of its own: solid waiting, breathing pouring.

        Two of the five pattern slots are overwritten to do it, so the stock
        rainbow idle and red/blue dispense chase are gone from this pump until
        the defaults are put back. That is the trade the mode makes.

        Segments interpolate towards the next one and wrap, so a lone segment
        holds a steady colour and a bright/dim pair breathes rather than
        blinks.

        Uploading is not showing: see show_patterns, which every caller owes
        the pumps once it has finished uploading to all of them.
        """
        dim = tuple(value * DISPENSE_DIM // 100 for value in (red, green, blue))
        # One turn on the bus for both, and the sync signal down across the
        # pair rather than coming back up in the gap between them.
        with self.bus, self._quiet_leds():
            return (self.set_dispenser_pattern(
                        dispenser, LED_PATTERN_IDLE, [((red, green, blue), IDLE_STEPS)])
                    and self.set_dispenser_pattern(
                        dispenser, LED_PATTERN_DISPENSE,
                        [((red, green, blue), BREATHE_STEPS), (dim, BREATHE_STEPS)]))

    def set_dispenser_error(self, dispenser):
        """Flash one pump red once a second, hard on and hard off.

        Red on its own cannot mean trouble, because red is a colour somebody
        may have chosen for a bottle. A flash is not a colour, so it can.

        Both the waiting and the pouring slot are overwritten, so the pump
        keeps flashing whatever the rest of the machine is doing. Putting it
        right is set_dispenser_color again.
        """
        with self.bus, self._quiet_leds():
            return (self.set_dispenser_pattern(
                        dispenser, LED_PATTERN_IDLE, ERROR_FLASH)
                    and self.set_dispenser_pattern(
                        dispenser, LED_PATTERN_DISPENSE, ERROR_FLASH))

    def set_dispenser_stock(self, dispenser):
        """Put one pump back to the animations it came with.

        What a pump does when nobody has chosen a colour for it. Not the same
        as sending nothing: a pump that had a colour and then had it cleared
        would otherwise go on showing the cleared colour until the machine was
        switched off and on.
        """
        with self.bus, self._quiet_leds():
            return (self.set_dispenser_pattern(
                        dispenser, LED_PATTERN_IDLE, STOCK_IDLE)
                    and self.set_dispenser_pattern(
                        dispenser, LED_PATTERN_DISPENSE, STOCK_DISPENSE))

    def show_patterns(self):
        """Make uploaded patterns the ones actually playing.

        An upload only rewrites the board's table of animations. The animation
        already running holds the segments it was given when it started, so
        until something starts it again the pump goes on showing what it was
        showing -- which is why colours appeared to be accepted, reported as
        sent, and changed nothing at all. Idle is where the machine sits
        between drinks, so idle is what to start.
        """
        return self.led_idle()

    def show_dispenser(self, dispenser, want, force=False):
        """Give one pump the animation it should be showing, if it is not already.

        `want` is an (r, g, b) tuple, or ERROR for the flash, or STOCK for the
        animations the firmware came with.

        Skipping what is already there is not a saved round trip, it is the
        whole thing working. Every custom segment a board is sent is taken from
        a pool of thirty-two that nothing ever hands back, so a pump re-sent its
        colour before each drink runs out of room in an evening -- and a pattern
        that would not fit is finished with no segments in it, which is a light
        that plays whatever is left at that address. Forgotten when the boards
        are found again, because a board that has restarted has forgotten too.

        `force` is for somebody pressing the button that says do it anyway. The
        pumps can be power cycled without the server noticing -- that is the
        situation the button is for -- and a memory of what they were told is
        exactly what is wrong by then.
        """
        if not force and self.led_showing.get(dispenser, STOCK) == want:
            return True
        if want == ERROR:
            ok = self.set_dispenser_error(dispenser)
        elif want == STOCK:
            ok = self.set_dispenser_stock(dispenser)
        else:
            ok = self.set_dispenser_color(dispenser, *want)
        # Half an upload may have landed, so a failure is recorded as knowing
        # nothing rather than as the stock animations -- which would read as
        # "already right" and stop the next attempt going out at all.
        self.led_showing[dispenser] = want if ok else _NOTHING
        return ok

    def mark_faulted(self, dispenser, why):
        """Record that this pump is not working. Returns True if that is news."""
        if dispenser in self.faulted:
            return False
        log.error("Dispenser %d marked faulty: %s", dispenser + 1, why)
        self.faulted.add(dispenser)
        return True

    def clear_fault(self, dispenser):
        """Record that this pump is working again. Returns True if that is news."""
        if dispenser not in self.faulted:
            return False
        self.faulted.discard(dispenser)
        return True

    def is_faulted(self, dispenser):
        return dispenser in self.faulted

    def set_dispenser_pattern(self, dispenser, pattern, segments):
        """Upload one animation to one pump: define, segments, finish.

        The pattern index is checked here because the firmware does not. Its
        range check reads the wrong variable, so an out-of-range index is
        accepted and then written past the end of a five-entry table.

        A define that is never finished leaves the board refusing the next one,
        so the finish goes out even when a segment fails on the way.

        The whole define-segments-finish conversation is one turn on the bus.
        Letting another thread's packet in partway is not a lost colour but a
        permanent one: the board is left mid-definition, and every later define
        it is sent is refused until it is power cycled.

        The sync signal stops for the duration, as it does for every other LED
        command. While it runs, each board bit-bangs its LED between the bytes
        of an arriving packet, and the receiver is polled with nowhere to put a
        byte that lands meanwhile.
        """
        if not 0 <= pattern < MAX_LED_PATTERNS:
            raise ValueError("LED pattern must be 0..%d" % (MAX_LED_PATTERNS - 1))
        if not 1 <= len(segments) <= MAX_PATTERN_SEGMENTS:
            raise ValueError("a pattern needs 1 to %d segments" % MAX_PATTERN_SEGMENTS)
        for (red, green, blue), steps in segments:
            if not all(0 <= value <= 255 for value in (red, green, blue)):
                raise ValueError("a colour channel is 0..255")
            # 255 is the firmware's "this segment has not started" marker, so a
            # step count of 255 would never be reached and the segment would
            # hold forever.
            if not 0 <= steps <= 254:
                raise ValueError("a step count is 0..254")

        spent = self.led_segments_used.get(dispenser, 0)
        if spent + len(segments) > MAX_PATTERN_SEGMENTS:
            # Sending it anyway is worse than not sending it: what comes back
            # is an acknowledgement, and what the pump shows is whatever was
            # left at the address the half-written pattern points at.
            log.error("Dispenser %d has no room left for LED patterns (%d of %d "
                      "segments spent). Power cycle the pumps to get it back.",
                      dispenser + 1, spent, MAX_PATTERN_SEGMENTS)
            return False

        with self.bus, self._quiet_leds():
            if not self.pattern_define(dispenser, pattern):
                return False
            sent = True
            try:
                for (red, green, blue), steps in segments:
                    # Counted whether or not the add is acknowledged: a lost
                    # answer does not mean a segment the board did not take,
                    # and over-counting costs a colour where under-counting
                    # costs the light itself.
                    self.led_segments_used[dispenser] = \
                        self.led_segments_used.get(dispenser, 0) + 1
                    if not self.pattern_add_segment(dispenser, red, green, blue, steps):
                        sent = False
                        break
            finally:
                finished = self._finish_pattern(dispenser)
            return sent and finished

    def _finish_pattern(self, dispenser):
        """Close a definition, and keep trying, because not closing it is worse.

        A board part way through a definition refuses every later one until it
        is power cycled -- so a lost finish does not cost this colour, it costs
        every colour this pump will be given for the rest of the evening. On a
        noisy chain the answer to it does go missing; seen as five pumps in a
        row losing exactly this packet and nothing else.
        """
        for attempt in range(PATTERN_FINISH_TRIES):
            if self.pattern_finish(dispenser):
                return True
            log.warning("Dispenser %d did not acknowledge the end of an LED "
                        "pattern (try %d of %d).",
                        dispenser + 1, attempt + 1, PATTERN_FINISH_TRIES)
        log.error("Dispenser %d is stuck part way through an LED pattern and "
                  "will refuse the next one until it is power cycled.",
                  dispenser + 1)
        return False

    @contextmanager
    def _quiet_leds(self):
        """Stop the sync signal while something is being said to the pumps.

        While it runs, every board bit-bangs its LED between the bytes of an
        arriving packet, and the receiver is polled with nowhere to put a byte
        that lands meanwhile. Nested, because a colour is two patterns and the
        signal coming back up in the gap between them is the same problem in a
        smaller window.
        """
        self._sync_depth += 1
        if self._sync_depth == 1:
            self._sync(0)
        try:
            yield
        finally:
            self._sync_depth -= 1
            if self._sync_depth == 0:
                self._sync(1)

    def pattern_define(self, dispenser, pattern):
        if self.software_only:
            return True
        return self._send_packet8(dispenser, PACKET_PATTERN_DEFINE, pattern)

    def pattern_add_segment(self, dispenser, red, green, blue, steps):
        if self.software_only:
            return True
        return self._send_packet8(dispenser, PACKET_PATTERN_ADD_SEGMENT, red, green, blue, steps)

    def pattern_finish(self, dispenser):
        if self.software_only:
            return True
        return self._send_packet8(dispenser, PACKET_PATTERN_FINISH, 0)

    # -----------------------------------------------
    # Past this point we only have private functions. 
    # -----------------------------------------------

    def _sync(self, state):
        """Turn on/off the sync signal from the router. This signal is used to syncronize the LEDs"""

        if self.software_only:
            return
        self.dispenser_select.sync(state)

    def _select(self, dispenser):
        """Private function to select a dispenser."""

        if self.software_only:
            return True

        # If for broadcast, then ignore this select
        if dispenser == 255:
            return

        # The index is the port: see dispenser_ids in __init__.
        self.dispenser_select.select(dispenser)

    def _send_packet(self, dest, packet):
        if self.software_only:
            return True

        with self.bus:
            return self._send_packet_locked(dest, packet)

    def _send_packet_locked(self, dest, packet):
        self._select(dest)
        self.ser.flushInput()
        self.ser.flushOutput()

        crc = 0
        for ch in packet:
            crc = crc16_update(crc, ch)

        encoded = pack7.pack_7bit(packet + pack("<H", crc))
        if len(encoded) != RAW_PACKET_SIZE:
            log.error("send_packet: Encoded packet size is wrong: %d vs %s" % (len(encoded), RAW_PACKET_SIZE))
            return False

        try:
            t0 = time()
            written = self.ser.write(b'\xff\xff' + encoded)
            if written != RAW_PACKET_SIZE + 2:
                log.info(written)
                log.error("*** send timeout")
                log.error("*** dispenser: %d, type: %d" % (dest + 1, ord(packet[1:2])))
                return False

            if dest == DEST_BROADCAST:
                return True

            ch = self.ser.read(1)
            t1 = time()
            log.debug("packet time: %f" % (t1 - t0))
            if len(ch) < 1:
                log.error("*** send packet: read timeout")
                log.error("*** dispenser: %d, type: %d" % (dest + 1, ord(packet[1:2])))
                return False
        except serial.SerialException as err:
            log.error("SerialException: %s" % err)
            return False

        ack = int.from_bytes(ch, 'little')
        if ack == PACKET_ACK_OK:
            return True
        if ack == PACKET_CRC_FAIL:
            log.error("*** send_packet: packet ack crc fail")
            log.error("*** dispenser: %d, type: %d" % (dest + 1, ord(packet[1:2])))
            return False
        if ack == PACKET_ACK_TIMEOUT:
            log.error("*** send_packet: ack timeout")
            log.error("*** dispenser: %d, type: %d" % (dest + 1, ord(packet[1:2])))
            return False
        if ack == PACKET_ACK_INVALID:
            log.error("*** send_packet: dispenser received invalid packet")
            log.error("*** dispenser: %d, type: %d" % (dest + 1, ord(packet[1:2])))
            return False
        if ack == PACKET_ACK_INVALID_HEADER:
            log.error("*** send_packet: dispenser received invalid header")
            log.error("*** dispenser: %d, type: %d" % (dest + 1, ord(packet[1:2])))
            return False
        if ack == PACKET_ACK_HEADER_IN_PACKET:
            log.error("*** send_packet: header in packet error")
            log.error("*** dispenser: %d, type: %d" % (dest + 1, ord(packet[1:2])))
            return False

        # if we get an invalid ack code, it might be ok. 
        log.error("send_packet: Invalid ACK code %d" % ord(ch))
        log.error("*** dispenser: %d, type: %d" % (dest + 1, ord(packet[1:2])))
        return False

    def _get_dispenser_id(self, dest):
        if dest != DEST_BROADCAST:
            try:
                return self.dispenser_ids[dest]
            except IndexError:
                log.error("*** send_packet to dispenser %d (of %d dispensers)" % (dest + 1, len(self.dispenser_ids)))
                return 255
        else:
            return dest

    def _send_packet8(self, dest, type, val0, val1=0, val2=0, val3=0):
        dispenser_id = self._get_dispenser_id(dest)
        if dispenser_id < 0:
            return False

        return self._send_packet(dest, pack("BBBBBB", dispenser_id, type, val0, val1, val2, val3))

    def _send_packet16(self, dest, type, val0, val1):
        dispenser_id = self._get_dispenser_id(dest)
        if dispenser_id < 0:
            return False

        return self._send_packet(dest, pack("<BBHH", dispenser_id, type, val0, val1))

    def _send_packet32(self, dest, type, val):
        dispenser_id = self._get_dispenser_id(dest)
        if dispenser_id < 0:
            return False

        return self._send_packet(dest, pack("<BBI", dispenser_id, type, val))

    def _receive_packet(self, quiet=False):
        if self.software_only:
            return True

        header = 0
        scanned = 0
        give_up_at = monotonic() + HEADER_DEADLINE
        while True:
            # Traffic, but never the header. Timeout rather than an error of
            # its own, because every caller already handles this one and a new
            # failure mode would reach them as an exception out of a pour.
            if scanned >= MAX_HEADER_SCAN or monotonic() > give_up_at:
                if not quiet:
                    log.error("receive packet: %d bytes and no header. Either "
                              "something else is talking on the bus or nothing "
                              "is there.", scanned)
                return (PACKET_ACK_TIMEOUT, "")

            ch = self.ser.read(1)
            scanned += 1
            if len(ch) < 1:
                if not quiet:
                    log.error("receive packet: response timeout")
                return (PACKET_ACK_TIMEOUT, "")

            if (ord(ch) == 0xFF):
                header += 1
            else:
                header = 0

            if header == 2:
                break

        ack = PACKET_ACK_OK
        raw_packet = self.ser.read(RAW_PACKET_SIZE)
        if len(raw_packet) != RAW_PACKET_SIZE:
            if not quiet:
                log.error("receive packet: timeout")
            ack = PACKET_ACK_TIMEOUT

        if ack == PACKET_ACK_OK:
            packet = pack7.unpack_7bit(raw_packet)
            if len(packet) != PACKET_SIZE:
                ack = PACKET_ACK_INVALID
                if not quiet:
                    log.error("receive_packet: Unpacked length incorrect")

            if ack == PACKET_ACK_OK:
                received_crc = unpack("<H", packet[6:8])[0]
                packet = packet[0:6]

                crc = 0
                for ch in packet:
                    crc = crc16_update(crc, ch)

                if received_crc != crc:
                    if not quiet:
                        log.error("receive_packet: CRC fail")
                    ack = PACKET_ACK_CRC_FAIL

        # Send the response back to the dispenser
        if self.ser.write(ack.to_bytes(1, 'little')) != 1:
            if not quiet:
                log.error("receive_packet: Send ack timeout!")
            ack = PACKET_ACK_TIMEOUT

        if ack == PACKET_ACK_OK:
            return (ack, packet)
        else:
            return (ack, "")

    def _receive_packet8(self, quiet=False):
        ack, packet = self._receive_packet(quiet)
        if ack == PACKET_ACK_OK:
            data = unpack("BBBBBB", packet)
            return (ack, data[2])
        else:
            return (ack, 0)

    def _receive_packet8_2(self, quiet=False):
        ack, packet = self._receive_packet(quiet)
        if ack == PACKET_ACK_OK:
            data = unpack("BBBBBB", packet)
            return (ack, data[2], data[3])
        else:
            return (ack, 0, 0)

    def _receive_packet16(self, quiet=False):
        ack, packet = self._receive_packet(quiet)
        if ack == PACKET_ACK_OK:
            data = unpack("<BBHH", packet)
            return (ack, data[2], data[3])
        else:
            return (ack, 0, 0)

    def _clear_startup_log(self):
        self.startup_log = ""

    def _log_startup(self, txt):
        log.info(txt)
        self.startup_log += "%s\n" % txt
