#!/usr/bin/env python

from bartendro import app, db, SQLALCHEMY_DATABASE_FILE
import logging
import logging.handlers
import os
import sys
import argparse
import sqlite3
import subprocess

try:
    import memcache
except ImportError:
    memcache = None

from bartendro.global_lock import BartendroGlobalLock
from bartendro.router import driver
from bartendro import mixer
from bartendro import network
from bartendro.error import BartendroBrokenError, SerialIOError
from bartendro.options import load_options

RPI_CPU_IDS_FOR_TTYAMA0 = ["0002", "0003", "0004", "0005",
                           "0006", "0007", "0008", "0009",
                           "000d", "000e", "000f", "0010",
                           "0013", "0011", "0012", "a01041",
                           "a21041", "900092"]
DEFAULT_SERIAL_DEVICE = "/dev/ttyS0"
LEGACY_SERIAL_DEVICE = "/dev/ttyAMA0"


def determine_serial_device():

    try:
        f = open("/proc/cpuinfo", "r")
    except IOError:
        return DEFAULT_SERIAL_DEVICE

    for line in f.readlines():
        if line.startswith("Revision"):
            line = line.strip()
            ver = line[11:]
            if ver in RPI_CPU_IDS_FOR_TTYAMA0:
                f.close()
                return LEGACY_SERIAL_DEVICE

    f.close()
    return DEFAULT_SERIAL_DEVICE


def determine_version():
    """Best-effort build identifier, shown on the admin options page.

    A deployed copy is rsynced without its .git directory, so asking git is
    expected to fail there -- and a missing version string is no reason to
    refuse to pour drinks. deploy.sh writes version.txt for exactly this case.
    """

    if os.path.exists("version.txt"):
        with open("version.txt", "r") as f:
            return f.read().strip() or "[unknown]"

    try:
        out = subprocess.check_output(["git", "rev-parse", "HEAD"],
                                      stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, OSError):
        return "[unknown]"

    sha = out.decode("utf-8", "replace").strip()
    return "git commit " + sha[:10] if sha else "[unknown]"


version = determine_version()

LOG_SIZE = 1024 * 500  # 500k maximum log file size
LOG_FILES_SAVED = 3    # number of log files to compress and save


parser = argparse.ArgumentParser(description='Bartendro application process')
parser.add_argument(
    "-d",
    "--debug",
    help="Turn on debugging mode to see stack traces in the error log",
    default=False,
    action='store_true'
)
parser.add_argument(
    "-t",
    "--host",
    help="Which interfaces to listen on. Default: 127.0.0.1",
    default="127.0.0.1",
    type=str
)
parser.add_argument(
    "-p",
    "--port",
    help="Which port to listen on. Default: 8080",
    default="8080",
    type=int
)
parser.add_argument(
    "-s",
    "--software-only",
    help="Run only the server software, without hardware interaction.",
    default=False,
    action='store_true'
)
parser.add_argument(
    "--reload",
    help="Restart when a source file changes. For development only.",
    default=False,
    action='store_true'
)

args = parser.parse_args()

try:
    import uwsgi
    have_uwsgi = True
except ImportError:
    have_uwsgi = False


def print_software_only_notice():
    print("""If you're trying to run this code without having Bartendro hardware,
you can still run the software portion of it in a simulation mode. In this mode no 
communication with the Bartendro hardware will happen to allow the software to run.
To enable this mode, set the BARTENDRO_SOFTWARE_ONLY environment variable to 1 and 
try again:

    > export BARTENDRO_SOFTWARE_ONLY=1

""")


# Set up logging
if not os.path.exists("logs"):
    os.mkdir("logs")

handler = logging.handlers.RotatingFileHandler(
    os.path.join("logs", "bartendro.log"),
    maxBytes=LOG_SIZE,
    backupCount=LOG_FILES_SAVED
)
logging.basicConfig(format='%(levelname)s: %(message)s', level=logging.INFO)
logger = logging.getLogger('bartendro')
logger.addHandler(handler)
logger.info("Bartendro start up sequence:")

def simulation_wanted():
    """Whether to run without hardware: asked for on the command line, in the
    environment, or by the saved setting.

    Read straight from the database because the options are not loaded yet --
    loading them asks the driver how many dispensers there are, and the driver
    is what this decides how to open.
    """
    if args.software_only or int(os.environ.get('BARTENDRO_SOFTWARE_ONLY') or 0):
        return True
    try:
        con = sqlite3.connect(SQLALCHEMY_DATABASE_FILE)
        try:
            row = con.execute(
                "SELECT value FROM option WHERE key = 'simulate_hardware'").fetchone()
        finally:
            con.close()
        return bool(row) and str(row[0]).strip().lower() in ('1', 'true', 'yes')
    except Exception as err:
        logger.warning("Could not read the simulation setting: %s", err)
        return False


app.software_only = simulation_wanted()
app.num_dispensers = 15

#TODO: Should create a database if none is found.
if not os.path.exists("bartendro.db"):
    print("bartendro.db file not found. Please copy bartendro.db.default to bartendro.db in order to provide Bartendro with a starting database.")
    sys.exit(-1)

# Create a memcache connection and flush everything
if memcache:
    try:
        app.mc = memcache.Client(['127.0.0.1:11211'], debug=0)
        app.mc.flush_all()
    except Exception:
        app.mc = {}
else:
    app.mc = {}

# Create the Bartendro globals to prevent multiple people from using it at the same time.
app.globals = BartendroGlobalLock()

def fall_back_to_simulation(err):
    """Carry on without hardware rather than dying where nobody can see it.

    This runs under systemd with Restart=always, so exiting here is a crash
    loop: the server never comes up, the screen never loads, and the setting
    that asked for hardware cannot be changed back. Simulation keeps the
    machine reachable and the error is shown on every page until it is fixed.
    """
    print()
    print(err)
    print()
    print_software_only_notice()

    app.software_only = 1
    app.driver = driver.RouterDriver(device, True)
    app.driver.open()
    return err


def light_the_dispensers():
    """Push every stored pump colour. Never worth failing a startup over."""
    from bartendro.view.ws.dispenser import apply_dispenser_colour
    from bartendro.model.dispenser import Dispenser
    lit = 0
    try:
        for dispenser in db.session.query(Dispenser).order_by(Dispenser.id).all():
            if apply_dispenser_colour(dispenser):
                lit += 1
    except Exception as e:  # noqa: BLE001 -- a dark LED is not a startup failure
        logging.warning("Could not light the dispensers: %s" % e)
    return lit


device = determine_serial_device()

startup_err = ""
# Start the driver, which talks to the hardware
try:
    app.driver = driver.RouterDriver(device, app.software_only)
    app.driver.open()
    logging.info("Found %d dispensers across %d positions."
                 % (app.driver.found(), app.driver.count()))
except BartendroBrokenError:
    startup_err = fall_back_to_simulation(
        "Cannot open I2C interface to a router board. If a router board is "
        "connected, please turn off Bartendro, wait 3 seconds and then turn back on.")
except SerialIOError:
    startup_err = fall_back_to_simulation(
        "Cannot open serial interface to a router board.")

app.startup_err = startup_err

with app.app_context():
    if app.startup_err:
        logger.info("Bartendro failed to start:")
        logger.error(err)
    else:
        app.options = load_options()

        # Bring up whichever network the operator configured. Skipped in
        # software-only mode: that is the bench case, where the machine is
        # reached over the very wifi this call would tear down and replace.
        # The admin Network page still drives the real radio there -- only the
        # automatic boot-time switch is withheld.
        if not app.software_only:
            network.apply_boot_config(app.options)

        app.mixer = mixer.Mixer(app.driver, app.mc)

        # The pumps keep their colour in their own memory and lose it when
        # they restart, so a machine that has just come up shows the plain
        # blue of a board nobody has spoken to until somebody goes and presses
        # Set lights. It knows what colour each one should be; it may as well
        # say so.
        if not app.software_only:
            lit = light_the_dispensers()
            if lit:
                logging.info("Lit %d dispensers in their own colours." % lit)

        if app.software_only:
            logging.info("Running SOFTWARE ONLY VERSION. No communication between software and hardware chain will happen!")

        logging.info("Bartendro started")
        app.debug = args.debug
        app.version = version

    if __name__ == '__main__':
        # Never the reloader, whatever debugging is set to. It runs this file
        # twice -- once to watch and once to serve -- and everything above
        # happens in both: two processes opening the same serial port, the same
        # I2C bus and the same GPIO pins.
        #
        # The pair then fight over discovery. One asks every port who is there
        # and tells them to stop answering; the other asks afterwards and hears
        # nothing, and it is the second one that serves the pages. A machine
        # with fifteen working pumps reports none.
        # Watches the tag reader, if this machine has one plugged in. Never
        # fatal: without one the bar still pours, guests just go unattributed
        # -- and a bench can put tags on the stream with POST /ws/scans.
        from bartendro import scanner
        scanner.start(app)

        # The reloader runs the app in a child process and restarts it when a
        # file changes: what you want while writing code, and never what you
        # want on the robot, where it would open the serial port twice and grab
        # the tag reader twice. dev.sh passes it only alongside --software-only.
        app.run(host=args.host, port=args.port, use_reloader=args.reload)
