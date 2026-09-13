#!/usr/bin/env python

import sys
import logging
from time import sleep
from bartendro.error import BartendroBrokenError
from bartendro import app
from bartendro import fsm

ROUTER_BUS = 1
ROUTER_ADDRESS = 4
ROUTER_SELECT_CMD_BEGIN = 0
ROUTER_CMD_SYNC_ON = 251
ROUTER_CMD_SYNC_OFF = 252
ROUTER_CMD_PING = 253
ROUTER_CMD_COUNT = 254
ROUTER_CMD_RESET = 255

log = logging.getLogger('bartendro')

# `smbus` ships with i2c-tools as a distro package, which cannot be installed
# into the project venv. `smbus2` is a pure-Python drop-in offering the same
# SMBus(bus) / write_byte(addr, value) calls this module uses, and does install
# from PyPI -- so prefer the system one where it exists and fall back to it.
try:
    import smbus
    smbus_missing = 0
except ImportError:
    try:
        import smbus2 as smbus
        smbus_missing = 0
    except ImportError:
        smbus_missing = 1


class DispenserSelect(object):
    '''This object interacts with the bartendro router controller to select dispensers'''

    def __init__(self, max_dispensers, software_only):
        self.software_only = software_only
        self.max_dispensers = max_dispensers
        self.router = None
        self.num_dispensers = 3
        self.selected = 255

    def _write_byte_with_retry(self, address, byte):
        try:
            self.router.write_byte(address, byte)
        except IOError as e:
            # if we get an error, try again, just once
            try:
                # Was `+ e`, which raised TypeError inside the error path and
                # masked the actual I2C failure with a confusing traceback.
                log.error("*** router send: error while sending. Retrying. %s", e)
                self.router.write_byte(address, byte)
            except IOError:
                app.globals.set_state(fsm.STATE_ERROR)
                raise BartendroBrokenError("Cannot write to I2C interface.")

    def reset(self):
        if self.software_only:
            return
        self._write_byte_with_retry(ROUTER_ADDRESS, ROUTER_CMD_RESET)
        sleep(.15)

    def select(self, dispenser):
        if self.software_only:
            return

        # NOTE: This code used to only send the select message if the dispenser changed.
        # but tracking which dispenser was last selected across many web server threads
        # is an extra pain I dont care to handle now. For now we'll just set the dispenser
        # for each packet we send.
        if dispenser < self.max_dispensers:
            self.selected = dispenser
            self._write_byte_with_retry(ROUTER_ADDRESS, dispenser)
            sleep(.01)

    def sync(self, state):
        if self.software_only:
            return
        try:
            if (state):
                self._write_byte_with_retry(ROUTER_ADDRESS, ROUTER_CMD_SYNC_ON)
            else:
                self._write_byte_with_retry(ROUTER_ADDRESS, ROUTER_CMD_SYNC_OFF)
        except IOError:
            app.globals.set_state(fsm.STATE_ERROR)
            raise BartendroBrokenError("Cannot write to I2C interface.")

    def count(self):
        return self.num_dispensers

    def open(self):
        '''Open the i2c connection to the router'''

        if self.software_only:
            return

        if smbus_missing:
            log.error("You must install the smbus module!")
            sys.exit(-1)

        log.info("Opening I2C bus to router")
        try:
            self.router = smbus.SMBus(ROUTER_BUS)
        except IOError:
            app.globals.set_state(fsm.STATE_ERROR)
            raise BartendroBrokenError("Cannot open I2C interface.")
        log.info("Done.")


if __name__ == "__main__":
    ds = DispenserSelect(15, 0)
    ds.open()
    ds.reset()
