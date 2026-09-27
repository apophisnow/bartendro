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

## Every screen keeps up on its own

A bar runs more than one screen: the tablet people walk up to, a board on the
wall, whatever the operator is holding. There is no store and no query cache
behind them -- each page fetches what it shows on mount and holds it -- so a
change made on one of them used to be invisible on the others until somebody
walked over and reloaded each one.

The machine therefore counts writes. One number, bumped by a response hook for
every successful write under `/ws/`, so nothing has to remember to announce
itself:

```
POST /ws/background      ->   revision 41
GET  /ws/changes         <-   event: change  {"revision": 41}   (server-sent events)
GET  /ws/status          <-   {..., "revision": 41}             (the fallback poll)
```

A screen that sees a number it was not holding reads its own data again.
*What* changed is deliberately not sent: a topic per kind of thing would mean
deciding, at every write, which topics it touches -- and that is the decision
that eventually gets forgotten. Re-reading a menu costs one request and cannot
be wrong.

Which means a background uploaded on the laptop appears on the counter, a price
set at the till reaches the wall, and a bottle marked empty takes the drinks
that use it off every menu in the room, all without anybody touching those
screens. The one deliberate exception is a page with an editor open: a list
refetching itself is harmless, a list refetching under somebody typing into it
is not, so those wait until the dialog closes.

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
you find out.

There is one migration, `0001`, and it goes from the schema this project
shipped in 2013 to the one it runs on now. `bartendro.db.default` is still at
that old schema, which is why a fresh install copies it and then upgrades. The
same migration writes the schema straight out when it finds an empty database,
so either starting point lands in the same place.

It does not downgrade. Stepping back off the end of a single migration lands on
a decade-old schema with everything since missing, which would not be a
rollback -- so to go back to a branch that predates a change, restore a copy of
the database rather than reversing anything. Keep one before upgrading; that is
the only honest undo for a migration that reads a machine's history and
rewrites it.

To work on a throwaway copy instead of your real one, set the database for both
the migrations and the server:

```sh
cp ui/bartendro.db /tmp/scratch.db
export BARTENDRO_DATABASE_URI=sqlite:////tmp/scratch.db
```

## Setting up a robot

The quickest way is the ready-made image: download `bartendro-<version>.img.xz`
from Releases, write it with Raspberry Pi Imager, boot, and open
`http://10.0.0.1/` on the `bartendro` wifi -- or `http://bartendro.local/`, if
you gave Imager your own network. `./scripts/build-image.sh` builds one; see
[docs/sdcard.md](docs/sdcard.md).

To set one up from a checkout instead, a Raspberry Pi that boots, is on the
network, and has SSH enabled is the only prerequisite. From your laptop:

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

What is on the machine and nowhere else is never overwritten by a deploy or
by re-running bootstrap, because the robot's copies are the real ones:
`ui/bartendro.db`, `ui/dispensers.json` (which pump is on which port),
`ui/instance/` (the session signing key, made on first boot), the uploaded
images and sounds under `ui/content/static/`, the logs, and `.venv` (built
for the Pi's architecture).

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
else's.

Settings -> Tags says which of those happened without going near a terminal:
the reader it opened and where, or why there is none and what names it looked
for. It also lists anything reader-shaped that is plugged in *now*, because the
device is opened once at startup and one plugged in since is not being read
however plainly it is there -- that pair disagreeing is the state worth saying
out loud, and it is fixed by a restart. While nothing is being read, the
switches below it cannot be turned on: they would decide what a tap means on a
machine where nothing taps. Turning one off is never blocked, so a reader
unplugged mid-party cannot strand a setting.

If a tap does nothing at all, the log says the same thing:

```sh
journalctl -u bartendro -b | grep -i "tag reader"
# Tag reader: ARM CM0 USB HID Keyboard on /dev/input/event0   -- open
# No tag reader found. Tags can still be typed in.            -- never matched
```

`python3 -c "import evdev; print([evdev.InputDevice(p).name for p in evdev.list_devices()])"`
lists what is plugged in. A udev rule giving the reader a stable symlink is
worth it if event numbers move about; permissions are not an issue, since the
service runs as root for the I²C bus anyway.

The "tap your glass" card over the menu belongs to whichever screen the reader
is plugged in beside, and two things decide that. With tags off entirely it
goes: it is a picture of a tag and an instruction to hold one against a reader,
and on a bar that will not pour without a name it would otherwise sit over the
menu all evening with no way to obey it. And once the bar has paired a screen
as a control -- said, in other words, which screen is the machine's own -- only
that screen shows it. Somebody reading the menu on their phone from across the
room cannot reach the reader, and a card telling them to tap a glass is noise
over the only thing they wanted. That screen also stops listening to the
reader's scans entirely, so one guest tapping a glass at the machine does not
open a welcome card in another guest's pocket.

A bar that has paired no control screen still shows it everywhere, because
nothing has told the machine which screen is its own and the tablet at the bar
is still the tablet at the bar. Pairing one is enough on its own -- the
"only paired screens may pour" switch is a separate question and need not be
on.

A tag may be a glass or a wristband, and which one an unknown number becomes
follows from the bar's switches at Settings -> Tags, which is also the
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
into, so everything downstream is the real path rather than an imitation of it.
`tap.sh` marks its tag as the reader's, which only an administrator may do:

```sh
./scripts/tap.sh 04:A2:24:B1                 # the dev server
./scripts/tap.sh 04A224B1 bartendro.local    # a real machine
```

`BARTENDRO_USER` and `BARTENDRO_PASSWORD` say whose login to use.

### Two kinds of tap

Every scan says where it came from. **reader** is the reader plugged into the
machine, which guests tap to say who they are. **staff** is anything posted to
`POST /ws/scans` -- a phone reading glasses into the back of the bar. The
server sets it from who posted, never from what the browser claims, and sends
staff scans only to staff: the counter tablet never hears one, so entering a
crate of glasses in the back does not open a welcome for each of them, and a
band being set up does not log anybody in.

Staff pages -- Glassware, Wristbands, the dispensers -- hear both, so a bar
whose only reader is the one on the machine still enters its glasses with it.
"Listen to the machine's reader" on the Glassware and Wristbands pages turns
the reader off for them in that browser, for a bar with a scanner phone and a
queue of guests at the counter.

An Android phone can be the reader for staff. Open the glasses page on one and
it offers "Scan with this phone", or pair a phone as a **scanner** at Settings
-> Devices and it opens onto `/scanner`: a tag reader and nothing else, with
nobody logged in on it. Either way each tag read goes to `POST /ws/scans` and
comes back down the stream to the page that is entering glasses or handing out
bands. That is the answer to a boxful of new glasses -- you carry the reader to
the box rather than the box to the reader. It needs https, which is the next
section.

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

Which of the two pages a vessel is listed on follows from that and nothing
else. On a pump it is on Dispensers; off one it is on Glassware. So a bar with
forty tagged tumblers does not read past them to find which jug has run out,
and the glassware page does not offer to send a reservoir to the sink while a
pump is drawing from it. A jug lifted off pump 3 to be rinsed does go back to
the glassware list while it is off, which is a fair description of a jug in the
sink -- nothing is pouring out of it. The alternative was to remember what it
last held and keep it beside the pumps, which is a second rule to hold in your
head and an answer that depends on history rather than on where the thing is
standing.

The one thing a tap will stop and ask about is a pump nobody has stocked.
Normally a vessel takes what the pump holds, or tells the pump what it holds if
it is the half that knows; when neither can answer, the dispensers page asks
before the tag goes past the reader. A pump set to nothing pours nothing, and a
jug recorded as holding nothing is worse than no row at all.

One list of shapes serves both: "1 L Mason, 1000 ml, low at 150" said once and
then stamped onto six jars as their tags are tapped, exactly as "Rocks, 300 ml"
is stamped onto forty tumblers. Stamped rather than looked up, so re-measuring
a shape later resizes nothing already entered.

### How much of a glass a drink gets

A shape is measured once -- off a jug, or off the side of the box -- and then
stamped onto forty tumblers, so the number describes the shape well and any
particular glass of it only roughly. A drink poured to its last millilitre goes
on the bar, and what did land in the glass is not the drink anybody chose. So a
drink is held to a tenth under the stated size, and *Use exact glass sizes*
under UI and Guest Experience turns that off for a bar that measured its
glasses rather than its shapes.

The rule is applied once, on the server, where the session is filled in -- so
the menu, the shots page and the overfill offer all draw against the right
ceiling without any of them knowing the rule exists.

It has never applied to the vessels on the pumps and does not now. A jug is
filled to its shape's capacity because that is what filling a jug means, and
shorting every fill by a tenth would overstate what a pour costs and understate
what is left.

### What a fill costs

The retail bottles are not rows anywhere. Price the *ingredient* once on the
Ingredients page -- `bottle_ml` and `bottle_cost`, "a 1 L carton costs £2.40" --
and that is the carton.

Then "Fill it up" on the pump fills it, on the press. To the top, with whatever
that pump holds, at that ingredient's rate -- there is nothing to ask. A vessel
is filled because somebody has just filled it; what went in is what the pump
holds; and what it cost is the catalogue's business, a rate per millilitre
times the amount, worked out at that moment and written down. Every pour out of
that jug is costed against what went into it rather than against the catalogue,
and the pour log keeps the snapshot too.

The two things that press does not decide are decided where they belong. What
a jug holds is changed on the pump, and the vessel standing on it follows.
What anything costs is changed on the ingredient.

Re-pricing an ingredient is the one place a price is ever said, and it reaches
the next fill and nothing already standing on a pump. That is what the stamp is
for: the jug on pump 3 keeps the rate it was filled at until somebody fills it
again.

Scanning a vessel means the same thing as that button, which is the point of
both: it has just been filled to the top.

*Partial fill*, the button beside it, is for the jug that only got two of the
three cartons it would hold. It asks one thing -- how much went in -- and adds
that to what is already counted, because people know what they poured rather
than what a jug now contains. Price is not asked there either.

It earns its place because both of the alternatives misreport. Pressing the
full one over a half-filled jug records two litres that are not there, and the
low warning then comes two litres late -- that warning being the whole reason
the machine counts, with the level sensors off. Pressing nothing leaves the
count where it was, which after the jug ran dry is nearly zero, and a pump
reading empty drops its ingredient off the menu while two litres of it stand on
the machine.

Nothing goes in past the brim. A vessel recorded as holding more than it holds
makes every figure drawn from it wrong -- what is left, how full it reads, what
a pour out of it costs -- and none of them say why.

A bottle put straight on a pump needs none of that: it is full, at whatever it
was last priced at, which is one press and nothing typed.

What a fill costs is worked out per millilitre and never taken flat. Half a
litre out of a 750 ml bottle is two thirds of that bottle's price; a jar that
holds more than the bottle does costs more than one. Taking the total flat is
what priced a part fill at a whole bottle and made every drink out of it too
expensive.

A top-up is the one blend: what is already in there keeps the rate it was
stamped with, and what is going in gets today's.

A jug nobody has measured takes the catalogue bottle's size as it arrives on
the pump, the same as one entered by tapping -- one rule for how big the thing
is, wherever it came from. Where the ingredient has no catalogue bottle either,
the machine can size neither the jug nor what went into it, so it records no
fill at all and says so. The pump still pours; a bar that never measures
anything is the fallback the whole feature rests on. What it will not do is
report a jug it cannot measure as empty.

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

### Screens that may not pour

Two rules decide it, both enforced by the server: the screen has to be a
control rather than a display where pairing is on, and somebody has to be
logged in where `must_login_to_dispense` is. Staff are past the first of those
outright -- a password outranks a cookie, and pairing is only ever about the
screens nobody has logged into.

They are independent, and neither has anything to say about the other: a
properly paired control tablet with nobody logged in is refused by the second
rule alone, so the pairing switch changes nothing about it either way.

Where either refuses, the pour buttons are not drawn at all. A button that
cannot pour is a promise the screen does not keep. The menu is still worth
reading, so the cards stay and lose only their footer; on the shots page every
row *is* a button, so that list is replaced by the reason. The reason is said
once at the top rather than on every card, and it knows whether this bar has a
tag reader -- telling somebody to tap their glass at a machine with no reader is
the kind of wrong advice they will actually try.

`frontend/src/lib/pouring.ts` holds the copy of the rule and says which server
code each half of it mirrors -- if the two ever disagree, the server is right.

### Pairing a tablet

A screen the bar has not been introduced to may read the menu and log in, and
that is all, once `devices_required` is on. Somebody behind the bar makes a code
at Settings -> Devices and it is typed in on the tablet, from the menu behind
the face in the top bar -- "Pair this screen", which asks for no login of its
own. Being handed the code is the credential, and making somebody log in on the
screen they are setting up would defeat what pairing is for: the tablet on the
wall is the one with nobody on it.

The entry is there whether or not the bar is asking screens to pair, because
turning that on and then finding no way to pair anything is the corner this used
to have. Once a screen is paired it goes: pairing happens once, and an option
that can only tell you it has already happened is an option in the way. What
takes its place is the name it was paired under, small and grey in the corner of
that menu -- a label for staff standing in front of one of four identical
tablets, not somewhere to go.

A screen is paired as one of three things, chosen by the admin making the code
rather than by the screen: a **control** (the tablet at the counter, which
pours and hears the reader), a **display** (the dashboard on the wall), or a
**scanner** (a phone that reads tags for the staff pages -- see "Two kinds of
tap"). A scanner's pairing is a credential whether or not the bar is asking
screens to pair, because it is what stands in for a login on that phone.

### Running a pump by hand

Forward, Reverse and Stop on each pump of the Dispensers page run the motor for
as long as somebody holds the button. They are behind a switch at Settings ->
Hardware -> Cleaning & Maintenance, off by default.

That one pour is the only thing on the page nobody counts. `levels.drew`
deliberately ignores a hand-run pump, because the machine cannot know how long
the button was held -- so a bottle emptied this way leaves a count saying it is
full, and the bar finds out mid-drink. Everything needed during service is
measured instead: a shot, a test dispense, a fill.

Whether that matters is a fact about the bar rather than about the person, so
it is a setting rather than a role: the machine that is one person and the one
they built wants the buttons, and six bartenders on a busy night do not want a
row of them beside the stocking controls. The server refuses them with the
switch off as well -- a button nobody can see is not a permission.

*Stop* is never behind it. Turning the switch off while a pump is running would
otherwise leave a pump running and no way to stop it.

### Everything else, by hand

Settings -> Hardware -> Cleaning & Maintenance: flush the lines, reset the
pumps, re-read the levels, refresh the lights. These were a row across the top of the Dispensers page,
which is the page somebody works *during* a party -- so "empty every pump into
whatever is underneath" sat a thumb's width from "this bottle is full again".

Flushing runs the pumps for ten seconds. That is one move, not a cleaning
routine: moving the tubes, changing the water and drying the lines are still
somebody's job, and a guided cycle that walks staff through the whole of it is
a TODO on that page.

What *Clean Left* and *Clean Right* pick out is an open question, recorded in
the same TODO. `clean.py` splits the fifteen pumps into two fixed sets by index
-- `[4..10]` and `[0..3, 11..14]` -- and runs both the same way, so the code
reads as two groups of pumps; the machine's own naming is said to be about
which way the motors turn. The index sets are not the halves a row of pumps
would split into either. The buttons keep the names staff already know until
somebody settles it against the hardware.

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

Settings -> System -> Email, admin only. The machine cannot be a mail server: it sits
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

Two pages, answering two different questions. The **Dashboard** (Settings ->
Dashboard) is totals: how many, how much, what it cost, top drinks and
drinkers, a chart by the hour or the day. **Orders** is the log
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

Either a file or a web address, as the drink and ingredient pictures take. The
address is the one that gets used: the tablet at the bar has no camera roll to
upload from, and the machine fetching a picture itself saves downloading it on
a phone and sending it back. Whichever way it arrives it is re-encoded on the
way in, so nothing a browser might run is ever written to the card.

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
