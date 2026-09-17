# Bartendro

Everything that runs a Bartendro drink robot: the board firmware, the hardware
designs, the Flask server that drives the pumps, and the web interface people
actually touch.

This is a fork of the original Party Robotics tree, brought up to Python 3 and
given a new frontend. See [Licence](#licence) below.

## The two halves

| | |
|---|---|
| [`ui/`](ui) | Flask server. Owns the database, the pump driver, and the `/ws/*` JSON API. Python 3.11+, `uv`. |
| [`frontend/`](frontend) | React 19 + TypeScript + Vite. Builds to static files Caddy serves. |

They talk over HTTP and nothing else, but they live together so that a change
to the API and the change to its caller are one commit. Keeping them apart is
what let the frontend describe fields the server did not have.

## The contract between them

`ui/bartendro/schema.py` holds a pydantic model per response and per request
body. The endpoints take their bodies through them and serialise their answers
through them. Everything else is generated from there:

```
ui/bartendro/schema.py   ->   ui/openapi.json   ->   frontend/src/schema.d.ts
                    uv run scripts/gen-openapi.py    npm run gen:api
```

Three guards keep it honest. A response that does not match its model fails the
request instead of quietly sending something else. A body that does not match
its model never reaches the view. And CI checks the committed spec and types are
current -- so changing a shape without regenerating breaks the build rather than
the browser.

Every `/ws/` endpoint answers with JSON. Real failures are status codes (400
bad ask, 401 logged out, 422 a body that is not the shape the contract
describes, 503 busy, 500 broken); something that can fail without being an
error, like a pump that will not answer a ping, comes back as
`{ok: false, message}` at 200.

## Quick start

```sh
cd ui && uv run alembic upgrade head && cd ..   # after pulling a new migration
./scripts/dev.sh
```

Flask with simulated pumps, Vite in front of it, both on
<http://localhost:5173>. Nothing needs to be plugged in. Ctrl-C stops both.

Pass `--hardware` to talk to a router board wired to this machine instead.

`ui/bartendro.db` is your own copy and is never committed. The schema it holds
has to match the branch you are on, so run the upgrade above whenever a branch
adds one -- otherwise the first request that touches the new tables is where
you find out. To go back to a branch that predates a migration, downgrade
first: `cd ui && uv run alembic downgrade 0007`.

To work on a throwaway copy instead of your real one, set the database for both
the migrations and the server:

```sh
cp ui/bartendro.db /tmp/scratch.db
export BARTENDRO_DATABASE_URI=sqlite:////tmp/scratch.db
```

## Setting up a robot

A Raspberry Pi that boots, is on the network, and has SSH enabled is the only
prerequisite. From your laptop:

```sh
./scripts/bootstrap.sh                  # bartendro@bartendro.local
./scripts/bootstrap.sh pi@10.42.10.40   # somewhere else
```

That installs packages, enables I²C and the UART, builds the venv, creates the
database, installs Caddy and the systemd unit, copies a frontend build across,
reboots, and checks the machine answers. Safe to re-run.

Afterwards, to push changes:

```sh
./scripts/deploy.sh          # both halves
./scripts/deploy.sh --api    # Flask only
./scripts/deploy.sh --ui     # frontend only -- the fast loop
```

## On the robot

Everything lives in `/opt/bartendro`.

```
caddy :80 and :443       the only thing exposed
  /            ->  www/           the frontend build
  /ws/         ->  127.0.0.1:8080 Flask, via systemd (bartendro.service)
  /static/     ->  127.0.0.1:8080 uploaded drink photos
```

Flask has only ever listened on `127.0.0.1:8080`, in plain http, and still
does. Caddy terminates TLS in front of it. Both listeners serve the same site
out of one snippet in [`scripts/Caddyfile`](scripts/Caddyfile), so https cannot
quietly drift from http. Caddy logs to the journal:
`journalctl -u caddy -f`.

Flask runs as root: the router board is reached over I²C and the serial port,
the status LED over GPIO, and the wifi switching shells out to `nmcli`.

Four things on the machine are never overwritten by a deploy, because the
robot's copies are the real ones: `ui/bartendro.db`, `ui/dispensers.json`
(which pump is on which port), the uploaded images under
`ui/content/static/images/`, and `.venv` (built for the Pi's architecture).

## The tag reader

Glasses carry an NFC tag, and a guest taps one to say who they are. The reader
is a USB device plugged into the Pi that emulates a keyboard: it types the tag
and presses Enter.

That matters twice over. The keystrokes go to whatever has keyboard focus, so
`bartendro/scanner.py` opens the device and **grabs** it -- a tag typed into a
console login prompt is at best noise. And the reader is on the machine while
the screen that cares is a browser somewhere else, so scans are pushed out over
server-sent events at `/ws/scans` and the browser posts the tag back to
`/ws/scan`, which is the same path a typed-in tag takes.

The reader is found by name, because "a device with keys on it" also describes
the keyboard somebody may be standing at. Readers disagree about what to call
themselves, so several names are tried -- `RFID`, `NFC`, and `ARM CM0`, the last
being the reader on the bar, which is named after the microcontroller inside it
and says nothing about what it does:

```sh
# /etc/default/bartendro
BARTENDRO_SCANNER_NAME=Acme          # a substring of the name, tried by itself
BARTENDRO_SCANNER=/dev/input/event3  # or say exactly which, skipping the search
```

Naming one is how a reader none of the defaults reach gets found; it replaces
the defaults rather than joining them, so naming yours cannot pick up somebody
else's. If a tap does nothing at all, the log says which of these happened:

```sh
journalctl -u bartendro -b | grep -i "tag reader"
# Tag reader: ARM CM0 USB HID Keyboard on /dev/input/event0   -- open
# No tag reader found. Tags can still be typed in.            -- never matched
```

`python3 -c "import evdev; print([evdev.InputDevice(p).name for p in evdev.list_devices()])"`
lists what is plugged in. A udev rule giving the reader a stable symlink is
worth it if event numbers move about; permissions are not an issue, since the
service runs as root for the I²C bus anyway.

A tag may be a glass, a wristband or a bottle, and which one an unknown number
becomes follows from the bar's switches at Settings -> Tags, which is also the
list of every number in use. A band identifies and never authorises: it says
who, the same for a guest and for an administrator, and what follows from that
belongs to the account. A guest taps one instead of typing their name again;
staff tap one and then a PIN, since the number on a tag is readable by any
phone that gets near it.

Staff are given a band rather than claiming one -- claiming means typing a name
at the welcome screen, and a name is not evidence -- so somebody already behind
the bar hands it over at the Wristbands tab, which appears once wristbands are
switched on. A staff account with no PIN yet is offered one there, by an
administrator: setting somebody's PIN is granting a way into their account, and
that is not a thing to hand out along with a wristband. Retiring a band is how
one cut off at the end of a night stops being a way back in -- the number goes
back into circulation and the drinks it was part of keep the name they were
poured under.

Tabs for tag features the bar has switched off are not shown at all: Glassware
goes with glass tags, Wristbands with wristbands. The addresses still work, so
an old link opens the page.

A tag on a vessel is for the other side of the machine, and all of it lives on
the dispensers page. Pick what the next tap is for -- onto pump 5, or filled up
-- and then tap, which is an act for somebody with a two-litre jug in one hand
and no free finger for a list of fifteen pumps. A vessel the machine has not
seen becomes one as it goes, holding whatever that pump holds. This is also the
only way the machine can be told a bottle came back: `use_liquid_level_sensors`
is off by default, and without a sensor nothing else ever puts an empty pump
back into service.

Tags are never typed in as part of using the machine -- a glass is identified
by being tapped, and nothing else. What a bench without a reader has instead is
`POST /ws/scans`, which publishes a tag into the same hub the reader publishes
into, so everything downstream is the real path rather than an imitation of it:

```sh
./scripts/tap.sh 04:A2:24:B1                 # the dev server
./scripts/tap.sh 04A224B1 bartendro.local    # a real machine
```

Staff-only, since putting arbitrary tags on every screen in the building is not
something to leave open; `BARTENDRO_USER` and `BARTENDRO_PASSWORD` override the
credentials. The glasses page has the same thing behind "No reader plugged in?
Simulate a tap", for when you are already looking at it.

An Android phone can be the reader too. Open the glasses page on one and it
offers "Scan with this phone": each tag read goes to `POST /ws/scans` and comes
back down the stream, so it lands in the glasses list exactly as a tap on the
machine's own reader would. That is the answer to entering a boxful of new
glasses -- you carry the reader to the box rather than the box to the reader.
It needs https, which is the next section.

The same reader on its own, with no glasses list attached, is at Settings ->
Show advanced tools -> Tag reader, for checking that a tag reads at all.

None of it is required to pour. No reader, no `evdev`, or a device that will
not open leaves the machine serving drinks exactly as before; guests just go
unattributed.

### An account made before its person arrives

An administrator can add a staff member with no password and no PIN. The
account waits: there is no way into it until the person it is for opens the
login, picks "First time here?", and chooses their own. The alternative was
inventing a password for somebody who has not arrived and then reading it out
across a room, which is how a bar ends up with three people whose password is
the name of the bar.

What it costs is worth knowing before using it. Until the claim happens, the
name is the whole of what stands between that account and whoever types it. The
People page names every account sitting in that state and says so; the first
claim ends it; and setting a password when the account is made is still the
default. A PIN alone does not count as waiting -- that is somebody who has been
handed a wristband, which is somebody who has arrived.

### What a guest becomes

Tapping a glass makes an account. It is authenticated and not authorised: the
machine knows whose drink that was, and nothing else follows from it. From
their own account at `/me` they can add a photo -- which becomes their icon
wherever staff see them -- an email address, and a PIN.

The PIN is not a login, and tapping never asks for one. A glass is a bearer
token: whoever picks it up off the bar is logged in as its owner, and that is
the point of it -- a keypad between somebody and a drink would undo the whole
reason for a tag, and almost nobody would set one. What a PIN guards is the
narrow part a found glass could otherwise reach: that person's own
blood-alcohol figure, and their own details. Give it once and the session is
marked, the way `sudo` marks a terminal.

Changing a PIN they already have needs the old one, for the same reason. Staff
and admins keep a password too, because it is how they log in at all -- and
because a wristband is only a login when there is a PIN behind it.

A guest is forgotten again after half a minute of doing nothing (Settings ->
UI and Guest Experience -> Who may pour, 0 to never). Tapping a glass is both a question -- whose is this?
-- and a claim, and somebody who only wanted the question walks away still
logged in, leaving the next person at the machine pouring on their tab. Staff
and admins are exempt: they typed a password to get in.

The same clock puts the welcome screen back. With "require login to dispense"
on, that screen is up from the start but can be waved away with "Just looking",
because reading the menu is not pouring from it -- and because a screen with no
way past it also has no way to the button staff log in with. It returns once
whoever waved it away stops touching the machine. The server still refuses to
pour for anybody not logged in, so dismissing it buys the menu and nothing
else.

What the welcome screen asks for is the bar's decision, at Settings -> UI and
Guest Experience -> Data collection. A name is always asked, because without one there is nobody to
attribute a drink to; the photo, the address and the PIN are each switchable,
and all three are asked rather than required -- somebody who skips a field
still gets their drink.

## Vessels, glasses, and the one table under both

A tagged vessel is a tagged vessel whether somebody drinks out of it or a tube
goes into it, so there is one table. A mason jar is a glass on the shelf and a
reservoir on pump 5, and a bar that uses it for both should not have to enter
it twice under two numbers -- there is only one number.

What a vessel *is* is derived from what points at it: a dispenser means it is
on a pump, a claim means somebody is holding it, neither means it is on the
shelf. Never stored, so there is no flag to go stale. The three are mutually
exclusive physically and the machine enforces it -- standing a glass on a pump
takes it out of whoever's hand, and a vessel on a pump cannot be picked up by a
guest tapping it.

One list of shapes serves both: "1 L Mason, 1000 ml, low at 150" said once and
then stamped onto six jars as their tags are tapped, exactly as "Rocks, 300 ml"
is stamped onto forty tumblers. Stamped rather than looked up, so re-measuring
a shape later resizes nothing already entered.

### What a fill costs

The retail bottles are not rows anywhere. Price the *ingredient* once on the
Ingredients page -- `bottle_ml` and `bottle_cost`, "a 1 L carton costs £2.40" --
and that is the carton.

Then "Filled it" on the pump asks what went in. Three cartons is `3 ×`, and the
machine multiplies: 3000 ml at £7.20. Every pour out of that jug is costed
against what went into it rather than against the catalogue, and the pour log
keeps the snapshot, so re-pricing juice next month does not rewrite what
tonight cost.

A bottle put straight on a pump needs none of that: it is full, at whatever it
was last priced at, which is one press and nothing typed.

How much went in is its own number, and not the vessel's capacity. Three litres
in a four-litre jug is a fill of 3000; pricing it against 4000 made every drink
out of it a quarter too cheap, which is what it used to do.

## What the bar looks like to whoever walks up

Settings -> UI and Guest Experience is one page for everything the bar decides
about the person standing in front of the machine: what it calls itself, the
units and currency everything is read in, who may pour, what the welcome screen
asks for, whether anybody is shown a blood-alcohol estimate, the picture behind
the menu, and the joke button. These were seven cards scattered down the
settings page between the liquid level sensors and the restart button.

The name is the heading on every screen and the name in the browser tab. It was
"Bender 9000" typed into two files, which meant a bar running two of these had
two machines with the same name over both. Blank goes back to the shipped one:
an empty heading reads as a broken screen rather than as a choice.

The drinks themselves stay on the Menu tab -- serving sizes and what a guest may
choose are worked during a party, and the rest of this is set before one.

## The board on the wall

`/dashboard` is public and hangs where the party can see it. `?hours=` sets the
window; twenty-four rolling hours by default, because a party that runs past
midnight is still one party.

It leads with the count, then the single most popular drink of the night, then
a live feed: "Bob ordered a Tequila Sunrise, just now", newest first, ten deep,
sliding in as they land. A leaderboard of ten with bar charts is a thing to
study and nobody studies a wall -- they glance at it, and what a glance carries
is one fact and some movement.

The feed carries names, which is the one thing the endpoint behind it used to
refuse outright. A bar announcing who ordered what on a screen is doing what a
bartender does out loud, to the same room. What stays out is what was never
about the party: per-ingredient volumes, which say how the bar is stocked, and
money -- and the feed is the newest few pours rather than a tally per person, so
the wall never says how much anybody has had. That figure needs a login. A bar
that does not want names on a wall does not hang the wall.

## Email

Settings -> Email, admin only. The machine cannot be a mail server: it sits
behind a domestic router, often on its own access point with no route out, and
mail from an address nobody can verify is mail nobody receives. So the bar
supplies a server -- host, port, encryption, credentials, a from-address.

The password is never sent back to the page, the same rule the wifi passwords
follow: the page is told whether one is set, and a blank field means untouched.
Send a test message before believing any of it. Four settings that are each
plausible on their own and wrong together is the ordinary way this goes, and
without a test the failure turns up three weeks later as a bar that never got
the notice about the gin.

Two things get sent. A **notice** goes to the address under "send notices to"
when a bottle goes low or empty -- the one fact about a bar nobody sees, because
nobody is standing there. Once, on the way down: a pump still low after the next
pour is still low, and a bar told so after every drink stops reading any of
them. A **guest** who gave an address can ask for their evening from their own
page at `/me`, which is asked for rather than sent -- a machine that emails
somebody because they tapped a glass is one nobody taps twice.

Leave the host blank and none of it happens, which is how it ships. Nothing here
can hold up a pour: messages go out on a thread, and a failure is a line in the
log for whoever asks why the email never came.

## What has been poured

Two pages, answering two different questions. **Pours** (Settings -> Pours) is
totals: how many, how much, top drinks, a chart by day. **Orders** is the log
-- one row per drink, newest first, with the name it had at the time and whose
hand it went into, filterable by person. That is the one asked during a party:
did that go through, what did they have.

Orders is staff, not admin. Somebody asking is usually the person holding the
shaker.

A guest sees their own on their own page at `/me`, and only their own. "Me" is
its own address rather than a user id passed in, so there is nowhere to put
somebody else's number; asking the staff endpoint for one is refused outright.

## Bill Murray

Off by default. Switched on, some fraction of "feeling lucky" presses is not a
drink off the menu but a shot of tequila nobody ordered, with the appropriate
quotation. It never fires on a machine with no tequila plumbed in: the server
works out which ingredient a shot would come from by walking up the ingredient
tree from what is actually loaded, and sends 0 when the answer is none.

The picture is `frontend/public/images/bill-murray.jpg`, with a drawn
silhouette beside it at `bill-murray.svg` that the screen falls back to if the
photograph is ever missing. The photograph in this tree was added by the
machine's owner for their own bar. Bill Murray is a real person and his
likeness is not this project's to license, so anyone forking this should
satisfy themselves about the picture they ship -- deleting the .jpg leaves the
feature working on the silhouette.

## The picture behind the menu

Settings -> UI and Guest Experience -> Background, admin only. Uploaded like a drink photograph but kept
larger, because it fills a screen rather than a card -- still bounded, since
the machine serves it over its own access point.

It comes with a darken and a blur, both defaulting to something rather than
nothing. A photograph at full contrast behind a list of drinks is unreadable,
and the operator who uploads one wants a background rather than a wallpaper.
Removing it takes the file off the card as well.

## https, and why

Chrome offers Web NFC to a secure context and nothing else, so a phone can read
a glass or reach the machine over http, never both. There is no public name to
get a real certificate for, and the machine spends half its life serving its
own wifi with no route to a certificate authority -- so it runs one.

That is [Caddy](https://caddyserver.com)'s `local_certs`, and it is the whole
reason Caddy is here rather than nginx. The authority's root lasts ten years;
the certificate actually served lasts **twelve hours** and Caddy reissues it
itself. There is no renewal to run and nothing that quietly expires two years
from now, which is the failure mode of every hand-rolled openssl script.

Flask is untouched by all this: it listens on `127.0.0.1:8080` in plain http,
as it always has.

To trust the machine on a phone, once:

1. Open `http://bartendro.local/bartendro-ca.crt` and let it download. Plain
   http on purpose: this is the file that makes https trustworthy, so fetching
   it over https would be asking the question in order to answer it. It is a
   public certificate holding no secret.
2. Settings -> Security -> Encryption & credentials -> Install a certificate ->
   CA certificate.

Then `https://bartendro.local/` loads clean, and the glasses page can read tags
with the phone that is looking at it.

### Addresses have to be spelled out

Names are in [`scripts/Caddyfile`](scripts/Caddyfile) and never change.
Addresses do, and they cannot be left to Caddy's on-demand issuance: a browser
opening `https://192.168.1.47/` sends no server name -- there is no name to
send -- so the certificate has to exist before the connection does. On-demand
solves this for names and cannot solve it for addresses.

So `provision.sh` writes whatever the machine currently answers on into
`/etc/default/bartendro-caddy`:

```sh
BARTENDRO_ADDRESSES=", https://192.168.1.47"
```

`10.0.0.1` -- the hotspot address, which is the case that actually matters --
is already in the Caddyfile. Re-run `provision.sh` after the machine moves to a
network you want to reach it by address on. This is worth caring about because
Android resolves `.local` names poorly, so the phone may well need the address.

### What is deliberately not done

http is **not** redirected to https, and no HSTS header is sent. A browser that
has not been taught this authority meets a full-page warning, and redirecting
would put that in front of everyone who walks up to the machine in exchange for
nothing they need. The tablet at the bar, `deploy.sh` and `tap.sh` all carry on
over http exactly as before.

A machine provisioned before Caddy needs `./scripts/bootstrap.sh` again rather
than a `deploy.sh`: deploying pushes code, and the web server is installed, not
deployed. Re-running is safe, and it stops and disables nginx -- left installed,
so undoing it is one `systemctl` away.

## Tests

```sh
uv run pytest                        # the server
cd frontend && npm test              # the frontend
uv run scripts/gen-openapi.py --check  # the spec still matches the endpoints
```

## Layout

```
ui/          Flask server, the database, and the pump driver.
frontend/    React web interface.
firmware/    C for the dispenser and router boards.
hardware/    Schematics and layouts for those boards.
scripts/     dev, bootstrap, deploy, gen-openapi, and the systemd and Caddy config.
docs/        Notes on the dispenser boards and the SD card image.
```

## Licence

Created by Pierre Michael and Robert Kaye. Copyright © Party Robotics 2010–2013.

Source code is under the GNU General Public License 2.0. The hardware
schematics and layouts are under Creative Commons Attribution-ShareAlike 3.0
Unported. Subdirectories may carry their own README and COPYING files.
