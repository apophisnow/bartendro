# -*- coding: utf-8 -*-
"""
The shapes the API answers with, and the ones it accepts.

These are the contract. Endpoints serialise through them, take their bodies
through them, the OpenAPI spec is generated from them, and
frontend/src/types.ts is generated from that -- so there is one description of
the API and TypeScript cannot disagree with Flask.

Two rules hold everywhere:

  - every /ws/ endpoint answers with JSON, never a bare string. What used to be
    `return ""` for success and `return "Dispenser 3 failed ping."` for failure
    is `Outcome` now. The old convention could not tell the UI apart from a
    proxy error page, and `/ws/reset` answering "ok\\n" was read by the admin
    page as a failure whose message was the word "ok".
  - a field that is sometimes absent gets a default instead. Optionality in the
    wire format becomes optionality in the generated TypeScript, and every
    caller then has to handle a case the server does not actually produce.

Real failures are HTTP status codes, as they already were: 400 for a bad ask,
403 for logged out, 503 for busy, 500 for broken. A body that is not the shape
the contract describes is a 422 -- see the Requests section at the foot of this
file for why that is a separate code from 400.
"""

from typing import Dict, List, Literal, Optional

from pydantic import (BaseModel, ConfigDict, Field, RootModel, create_model,
                      model_validator)


class Ok(BaseModel):
    """An action that either worked or raised. Nothing to report but that."""

    ok: Literal[True] = True


class Outcome(BaseModel):
    """An action that can fail without it being an HTTP error.

    A pump that will not answer a ping is a fact about the hardware, not a bad
    request, and the caller wants the sentence rather than a status code.
    """

    ok: bool
    message: str = ""


# --- The machine ------------------------------------------------------------

MachineState = Literal["starting", "checking", "ready", "low", "out", "pouring", "error"]


class Status(BaseModel):
    """Whether the machine can pour right now, and why not if it cannot."""

    state: MachineState
    ok: bool
    busy: bool
    message: str = ""
    #: How many pumps answered -- not how many positions the chain has. A
    #: person reading "15" while one pump sits unplugged learns nothing.
    dispensers: int = 0
    software_only: bool = False
    #: Simulation forced by BARTENDRO_SOFTWARE_ONLY in the environment, which
    #: the setting cannot override. Worth saying, or the toggle looks broken.
    simulate_forced: bool = False
    #: Which build of the browser app this machine is serving. A screen that
    #: sees a different one from the build it started with is a version behind
    #: and reloads itself. "" means this machine is not serving a built app --
    #: a development server -- and screens leave themselves alone. See
    #: bartendro/build.py.
    build: str = ""
    #: How many times anything on the machine has been written. Nothing to do
    #: with the hardware, and here because this is the one request every screen
    #: already makes on a timer: a screen watching this number learns that
    #: somebody changed something even if the /ws/changes stream never reached
    #: it. See bartendro/changes.py.
    revision: int = 0


#: What someone may do. A guest is authenticated without being authorised:
#: the machine knows who poured that drink and nothing else follows from it.
Role = Literal["admin", "staff", "guest"]

#: What the blood-alcohol estimate needs to know, and the only thing it is
#: asked for. "" is nobody having said, which is an answer the estimate is
#: built to take -- see bartendro/bac.py.
Sex = Literal["", "male", "female"]

#: What kind of bottle an ingredient is, as the menu names it. The shelf's
#: answer rather than the palate's -- see `character` for that one.
IngredientType = Literal["alcohol", "mixer", "bitters", "garnish", "unknown"]

#: A paired screen. "control" is the tablet people walk up to; "display" shows
#: the room how the night is going and cannot pour. "" is a browser the bar has
#: not paired.
DeviceRole = Literal["", "control", "display", "scanner"]


class Session(BaseModel):
    """Who this browser is logged in as."""

    authenticated: bool
    #: What they are called. Blank when nobody is logged in.
    user: str = ""
    #: 0 when nobody is. The pour log attributes to this.
    user_id: int = 0
    #: "guest" when nobody is logged in, which is also what an unauthenticated
    #: browser may do: pour, if the machine is set to allow it, and read the
    #: menu. So a screen can ask one question rather than two.
    role: Role = "guest"
    #: Their picture, so the bar screen can show whose evening this is without
    #: fetching the account behind it on every page. Blank if they have none,
    #: which is most people: the nav falls back to their initial.
    photo: str = ""
    #: How much of a drink the glass in their hand will take, in ml, or 0 when
    #: nobody knows -- they are holding none, or holding one the bar has never
    #: measured. Sent with the session so the menu can say a drink will not fit
    #: before it goes anywhere near the pumps. The server refuses an
    #: overfilling pour whatever the browser believed; this is so it rarely
    #: has to.
    #:
    #: What it will *take*, not what it holds: a tenth under the glass's stated
    #: size unless the bar has turned `exact_glass_sizes` on. The rule is
    #: applied here so every screen inherits it without knowing it -- see
    #: `pour_ceiling` in view/ws/vessel.py.
    glass_capacity_ml: int = 0
    #: Whether this machine still has no administrator with a password, which
    #: is what a fresh install is. Carried here because every screen already
    #: asks for the session on load, so the setup screen costs no extra request.
    setup_pending: bool = False
    #: Whether somebody else is already part-way through setting it up. Only
    #: meaningful while `setup_pending`.
    setup_taken: bool = False
    #: What kind of screen this browser is, if the bar has paired it. "" is an
    #: unpaired one, which may read the menu and log in and nothing else while
    #: `devices_required`. Nothing to do with the role above: that is who is
    #: standing here, this is which screen they are standing at.
    device: DeviceRole = ""
    #: What that screen was called when it was paired -- "the bar tablet", "the
    #: television". For staff standing in front of one of several, so they can
    #: tell which of the rows on the Screens page this is. Blank on an unpaired
    #: one, which is the same thing `device` says.
    device_name: str = ""
    #: Whether the bar is asking screens to be paired at all. Off, `device`
    #: means nothing and every screen may do what it always could.
    devices_required: bool = False
    #: Whether the bar has told the machine which screen is its own -- that is,
    #: whether any control screen is paired at all. Separate from the two above
    #: because it is about the bar rather than about this browser, and it is
    #: what lets a screen work out whether the reader is within reach of it:
    #: see `tapsHappenHere` in lib/welcome.ts.
    control_paired: bool = False
    #: Whether this person has set a PIN. False for almost everybody, which is
    #: the point: a PIN is opt-in and buys privacy rather than access.
    has_pin: bool = False
    #: Whether they have given it during this session. A PIN is a step-up, not
    #: a login -- tapping a glass never asks for one -- so this is what the
    #: screens holding somebody's own data check before showing them.
    pin_verified: bool = False


class Device(BaseModel):
    """One of the bar's screens, as the list of them shows it."""

    id: int
    name: str = ""
    role: DeviceRole = "control"
    #: Who let it in. Blank if that account has since been deleted.
    paired_by: str = ""
    created_at: int = 0
    last_seen: int = 0
    #: Whether this is the screen asking. A list that did not say would let
    #: somebody revoke the tablet they are standing at without realising.
    is_this_one: bool = False


class DeviceList(BaseModel):
    devices: List[Device] = Field(default_factory=list)


class PairingWanted(BaseModel):
    """What the screen being paired will be called, and what it may do.

    Settled by the admin making the code rather than by the device redeeming
    it: a screen allowed to name its own role would name the one that pours.
    """

    name: str
    role: DeviceRole = "control"


class PairingRequest(BaseModel):
    """A code somebody has typed into a new screen."""

    code: str


class PairingOffer(BaseModel):
    """A code to type into a new screen, shown once and never again.

    Once rather than stored, because it is kept hashed: the point is that a
    database taken off the machine carries no live codes.
    """

    code: str
    #: Unix seconds. The screen showing it can count down rather than letting
    #: somebody discover it went stale by typing it.
    expires_at: int
    name: str = ""
    role: DeviceRole = "control"


class SetupClaimed(BaseModel):
    """This browser is the one setting the machine up."""

    claimed: bool = True


class FirstAdmin(BaseModel):
    """Who is going to run this bar, and the password they will do it with.

    There is no old password to ask for: the whole point is that the machine
    shipped without one.
    """

    name: str
    password: str


class Restarting(BaseModel):
    restarting: Literal[True] = True


# --- Dispensers -------------------------------------------------------------

class DispenserInfo(BaseModel):
    id: int
    ingredient_id: int = 0
    ingredient_name: str = ""
    #: The vessel standing on this pump. Null for a pump with nothing on it.
    #: What pours from here is `ingredient_id` above either way -- loading a
    #: vessel writes both, so nothing in the pour path has to know this exists.
    vessel: Optional["Vessel"] = None
    level_reading: int = 0
    #: 0 = out, 1 = ok, 2 = low.
    level_state: int = 0
    #: Whether a pump answers at this place in the chain. A bottle assigned to
    #: a position with no pump behind it cannot be poured.
    connected: bool = True
    #: The id the pump itself answered discovery with, which belongs to the
    #: board rather than the position: `id` is where it is plugged in, this is
    #: which one it is. Null where nothing answers, and without hardware.
    pump_id: Optional[int] = None


class DispenserTicks(BaseModel):
    """Raw hall-sensor counts, for working out why a pump will not stop."""

    dispenser: int
    ticks: int
    dispensing: int
    over_current: int


class LedsApplied(BaseModel):
    #: Pumps whose light was put right -- in practice, the ones flashing
    #: because they are empty or faulted. A pump on the stock animations is
    #: work done and is not a pump lit.
    lit: int


class DispenserPointedAt(BaseModel):
    """Which pump is being singled out, and for how long."""

    dispenser_id: int = 0
    #: Seconds before the others come back on. The machine puts them back on
    #: its own, so a screen closed mid-hunt cannot leave the bar dark.
    seconds: int = 0


# --- Liquid levels ----------------------------------------------------------

class LiquidLevel(BaseModel):
    """One dispenser's calibration. Null where the sensor did not answer."""

    id: int
    low: Optional[int] = None
    out: Optional[int] = None
    current: Optional[int] = None


class LiquidLevelState(BaseModel):
    dispensers: List[LiquidLevel] = Field(default_factory=list)
    #: Mirrors the use_liquid_level_sensors option.
    enabled: bool = False


class LevelSet(BaseModel):
    """The reading that was just recorded as a threshold."""

    level: int


class LevelsSet(BaseModel):
    """The same, for every dispenser that answered, in chain order."""

    levels: List[int] = Field(default_factory=list)


# --- Network ----------------------------------------------------------------

class NetworkApplyResult(BaseModel):
    """Outcome of the last mode switch, polled once the box is reachable again."""

    busy: bool = False
    phase: Literal["idle", "applying", "ok", "failed"] = "idle"
    error: str = ""
    target: str = ""
    mode: Literal["ap", "client", ""] = ""
    finished_at: int = 0


class NetworkStatus(BaseModel):
    #: False when there is no wifi radio, or no NetworkManager to drive it.
    available: bool = False
    reason: str = ""
    mode: Literal["ap", "client", "unknown"] = "unknown"
    ssid: str = ""
    ip: str = ""
    connected: bool = False
    device: str = ""
    #: What the operator asked for, which may differ from what is live.
    configured_mode: Literal["ap", "client"] = "ap"
    configured_ssid: str = ""
    hidden: bool = False
    ap_ssid: str = "bartendro"
    #: Passwords are never sent back; these only say whether one is set.
    ap_secured: bool = False
    wifi_passwd_set: bool = False
    ap_ip: str = ""
    last_result: NetworkApplyResult = Field(default_factory=NetworkApplyResult)


class WifiNetwork(BaseModel):
    ssid: str
    #: 0-100, as NetworkManager reports it.
    signal: int = 0
    secure: bool = False


class WifiScan(BaseModel):
    networks: List[WifiNetwork] = Field(default_factory=list)


class NetworkApplying(BaseModel):
    """Accepted, and being applied on a worker thread. Poll /ws/network/result."""

    applying: Literal[True] = True
    mode: Literal["ap", "client"]
    target: str = ""
    ap_ip: str = ""


# --- Options ----------------------------------------------------------------

class SystemOptions(BaseModel):
    """Everything in the options table, typed.

    The rows are stored as text and read back with `int()`, and because
    `isinstance(True, int)` holds, every flag arrived at the browser as 0 or 1
    while the TypeScript claimed a boolean. Declaring them `bool` here makes
    pydantic do the conversion once, in the one place that should know.
    """

    simulate_hardware: bool = False
    use_liquid_level_sensors: bool = False
    must_login_to_dispense: bool = False
    #: What this machine calls itself. Blank falls back to the shipped name
    #: rather than leaving an empty heading at the top of every screen.
    machine_name: str = "Bender 9000"
    #: Ounces or millilitres, for everything anybody reads. Volumes are stored
    #: in millilitres whatever this says.
    metric: bool = False
    #: What the bar counts money in.
    currency_symbol: str = "$"
    drink_size: int = 150
    taster_size: int = 30
    shot_size: int = 30
    #: One spirit measure inside a mixed drink, which is not the same number as
    #: a shot poured on its own.
    standard_pour_ml: int = 44
    test_dispense_ml: int = 10
    show_strength: bool = True
    show_double: bool = True
    show_size: bool = True
    show_taster: bool = False
    strength_steps: int = 2
    show_feeling_lucky: bool = False
    #: Whether tapping an unknown glass offers the welcome form and enters the
    #: glass, or tells the guest to find a member of staff.
    guests_may_add_glasses: bool = True
    #: What the welcome screen asks for. A name is not among them: it is not
    #: optional, because without one there is nobody to attribute a drink to.
    #: These are asked, never required -- a guest who skips one still drinks.
    ask_for_photo: bool = True
    ask_for_email: bool = False
    ask_for_pin: bool = True
    ask_for_phone: bool = False
    #: Weight and sex feed one number and nothing else: the blood-alcohol
    #: estimate. Off by default -- a bar not showing that has no business
    #: asking.
    ask_for_weight: bool = False
    ask_for_sex: bool = False
    #: Whether anybody is offered that estimate at all.
    show_bac: bool = True
    #: Where the machine stops serving a guest. 0 switches it off. Guests
    #: only -- staff typed a password to get in, and a bartender locked out
    #: mid-service is a worse failure than the one this prevents.
    bac_cutoff: float = 0.15
    bac_warn: float = 0.0
    cutoff_pour: Literal["no", "told", "quiet"] = "no"
    cutoff_pour_choice: str = ""
    #: How long a guest known only by their glass stays logged in without
    #: touching anything. Seconds; 0 never logs them out. Staff and admins are
    #: exempt -- they typed a password to get in.
    guest_idle_seconds: int = 60
    #: A picture behind the drinks menu. Blank is the plain background.
    #: What the machine plays, and when. Each holds the URL of a clip -- one
    #: shipped under /sounds/, or one the bar uploaded under /static/sounds/.
    #: Blank is silence, which is a setting and not a failure.
    nfc_enabled: bool = True
    nfc_glasses: bool = True
    nfc_wristbands: bool = False
    #: Whether the dispensers page offers Forward, Reverse and Stop. Off,
    #: because a hand-run pump is the one pour nobody counts -- see
    #: `manual_pump_control` in options.py.
    manual_pump_control: bool = False
    #: Whether a glass's stated size is the amount a drink may fill it to.
    #: False holds a drink to a fraction under it, because a shape is measured
    #: once and stamped onto a crate. Never applied to the vessels on pumps.
    exact_glass_sizes: bool = False
    #: Whether a screen must be paired before it may pour, read tags, or
    #: see how the night is going. Only ever gates anonymous requests --
    #: staff and admins are asked for a password instead. Not a display
    #: option: the drinks screen learns its own standing from the session,
    #: which it already fetches, rather than from the bar's settings.
    devices_must_be_paired: bool = False
    sound_glass_claimed: str = "/sounds/chime.mp3"
    sound_glass_unassigned: str = ""
    sound_glass_scanned: str = ""
    sound_bac_cutoff: str = "/sounds/cutoff.mp3"
    sound_lucky_drink: str = ""
    sound_shot: str = ""
    #: The two sections the menu works out for itself: what has been poured
    #: most lately, and what nobody has filed. Neither is a drink_style row --
    #: Popular has no members to store and Other's members are the drinks
    #: pointing nowhere -- so the heading a row would carry is kept here
    #: instead: what it is called, where it sits among the sections, and
    #: whether to draw it. See DYNAMIC_SECTIONS in view/ws/drink.py.
    show_popular: bool = True
    popular_label: str = "Popular"
    #: Outside the 0..n the sections renumber into, so one comparator orders
    #: the menu and nothing has to decide who wins a tie.
    popular_rank: int = -1
    show_unfiled: bool = True
    #: `unfiled` names the mechanism because the label does not: the operator
    #: can call this heading whatever they like.
    unfiled_label: str = "Other"
    unfiled_rank: int = 1000
    show_virgin: bool = False
    virgin_label: str = "Virgin"
    virgin_rank: int = 900
    virgin_allows_bitters: bool = True
    show_handcrafted: bool = False
    handcrafted_label: str = "Hand Crafted"
    handcrafted_rank: int = 901
    background_image: str = ""
    #: Percent of black over it, and pixels of blur under it -- a photograph at
    #: full contrast behind a menu is unreadable.
    background_darken: int = 45
    background_blur: int = 3
    #: How opaque a card is, as a percentage. 100 is solid; below that whatever
    #: is behind it shows through, which is what makes a background picture
    #: part of the screen rather than a border round it.
    card_opacity: int = 100
    #: The bar's own colour as `#rrggbb`, or blank for the shipped theme. What
    #: it touches -- buttons, the focus ring, the chart -- is decided on the
    #: screen; this is only where the choice is kept.
    primary_color: str = ""
    #: Whether the board on the wall says who poured what. The bar's answer; a
    #: guest's own `hide_on_wall` is the other half, and either being no is no.
    wall_shows_names: bool = True
    #: A shot of tequila nobody asked for, occasionally, when feeling lucky.
    bill_murray: bool = False
    #: Percent of lucky presses that go that way, when it is on at all.
    bill_murray_chance: int = 10
    turbo_mode: bool = False
    #: Everyday ceiling on any one ingredient in a drink. Batch pours bypass it.
    max_ingredient_ml: int = 120
    #: Where the machine sends mail from. `smtp_password` is deliberately not
    #: here, for the same reason the two wifi passwords below are not: this
    #: model is what /ws/options answers with, so a field on it is a secret
    #: handed to the browser on every settings load. GET /ws/email reports
    #: whether one is set instead, and POST /ws/email is the only path that
    #: writes it.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: str = "starttls"
    smtp_username: str = ""
    smtp_from: str = ""
    smtp_notify: str = ""
    wifi_mode: str = "ap"
    wifi_ssid: str = ""
    wifi_hidden: bool = False
    ap_ssid: str = "bartendro"
    # `wifi_passwd` and `ap_passwd` are stored options and are deliberately not
    # here. This model is what /ws/options answers with, so a field on it is a
    # secret handed to the browser on every settings load -- while
    # `ws_network_status`, two files away, goes out of its way not to, and
    # reports `wifi_passwd_set` and `ap_secured` instead so the form can show a
    # placeholder. Two endpoints disagreeing about the same secret is one
    # endpoint being wrong, and it was this one.
    #
    # Leaving them out takes them out of OptionsPatch below as well, which is
    # the other half: the network page writes them through POST /ws/network,
    # which is the only path that has ever set them, and /ws/options now
    # refuses a key it should never have been carrying.


class EmailSettings(BaseModel):
    """Where this machine sends mail from, as a screen may see it.

    The password is not here and never comes back -- `password_set` is what a
    form needs to show a placeholder rather than an empty box. Same shape and
    the same reasoning as NetworkStatus two models up.
    """

    host: str = ""
    port: int = 587
    security: Literal["starttls", "ssl", "none"] = "starttls"
    username: str = ""
    #: Whether a password is set. Never what it is.
    password_set: bool = False
    #: What the machine sends as. Blank falls back to the username.
    sender: str = ""
    #: Where a notice about the machine goes. Blank is a bar that would rather
    #: not be emailed.
    notify: str = ""
    #: Whether anything can be sent at all, which is the host being set.
    configured: bool = False


class EmailSave(BaseModel):
    """Email settings to write. Anything not sent is left alone."""

    host: str = ""
    port: int = 587
    security: Literal["starttls", "ssl", "none"] = "starttls"
    username: str = ""
    #: Blank leaves whatever is stored, for the reason every other secret here
    #: works that way: the machine never sends the current one back, so a form
    #: cannot tell an untouched field from a deliberately emptied one.
    password: str = ""
    #: Which it says out loud instead.
    clear_password: bool = False
    sender: str = ""
    notify: str = ""


class EmailTest(BaseModel):
    """Somewhere to send a message that proves the settings work."""

    to: str = ""


class OptionsResponse(BaseModel):
    options: SystemOptions


class DisplayOptions(BaseModel):
    """What the drinks screen is allowed to know.

    An allowlist, not a filtered copy of the options table: that table holds
    the admin password, and an option added later must not leak simply because
    nobody remembered to exclude it.
    """

    #: What this machine calls itself, on every screen and in the browser tab.
    machine_name: str = "Bender 9000"
    metric: bool = False
    currency_symbol: str = "$"
    drink_size: int = 150
    taster_size: int = 30
    shot_size: int = 30
    standard_pour_ml: int = 44
    show_strength: bool = True
    show_double: bool = True
    show_size: bool = True
    show_taster: bool = False
    show_feeling_lucky: bool = False
    strength_steps: int = 2
    must_login_to_dispense: bool = False
    #: Whether the welcome screen offers to enter a glass it has never seen.
    guests_may_add_glasses: bool = True
    #: Which fields that screen puts up. It is shown to a browser that is not
    #: logged in, which is why these have to be here and not only in
    #: SystemOptions.
    ask_for_photo: bool = True
    ask_for_email: bool = False
    ask_for_pin: bool = True
    ask_for_phone: bool = False
    ask_for_weight: bool = False
    ask_for_sex: bool = False
    #: Whether the "show my BAC" button is offered.
    show_bac: bool = True
    #: Where the machine stops serving a guest, so the screen can say so
    #: before somebody presses a button that will refuse them. 0 is off.
    bac_cutoff: float = 0.15
    bac_warn: float = 0.0
    cutoff_pour: Literal["no", "told", "quiet"] = "no"
    cutoff_pour_choice: str = ""
    #: Seconds a guest may stand there doing nothing before the machine forgets
    #: them. 0 never does.
    guest_idle_seconds: int = 60
    #: The picture behind the menu, and what makes it readable behind text.
    #: What the machine plays, and when. Each holds the URL of a clip -- one
    #: shipped under /sounds/, or one the bar uploaded under /static/sounds/.
    #: Blank is silence, which is a setting and not a failure.
    nfc_enabled: bool = True
    nfc_glasses: bool = True
    nfc_wristbands: bool = False
    manual_pump_control: bool = False
    exact_glass_sizes: bool = False
    sound_glass_claimed: str = "/sounds/chime.mp3"
    sound_glass_unassigned: str = ""
    sound_glass_scanned: str = ""
    sound_bac_cutoff: str = "/sounds/cutoff.mp3"
    sound_lucky_drink: str = ""
    sound_shot: str = ""
    #: The two headings the menu draws for itself, which it cannot work out
    #: alone: it has the drinks and the sections, and these say what the other
    #: two headings are called, where they sit among the sections, and whether
    #: to draw them at all.
    show_popular: bool = True
    popular_label: str = "Popular"
    popular_rank: int = -1
    show_unfiled: bool = True
    unfiled_label: str = "Other"
    unfiled_rank: int = 1000
    show_virgin: bool = False
    virgin_label: str = "Virgin"
    virgin_rank: int = 900
    virgin_allows_bitters: bool = True
    show_handcrafted: bool = False
    handcrafted_label: str = "Hand Crafted"
    handcrafted_rank: int = 901
    background_image: str = ""
    background_darken: int = 45
    background_blur: int = 3
    card_opacity: int = 100
    primary_color: str = ""
    bill_murray: bool = False
    bill_murray_chance: int = 10
    max_ingredient_ml: int = 120
    #: Not an option: the absolute failsafe nothing may exceed, batch included.
    max_dispense_ml: int
    #: Not an option either: which ingredient a tequila shot would pour from,
    #: or 0 if none is plumbed in. Worked out from what is loaded, so the
    #: screen does not have to guess.
    tequila_ingredient_id: int = 0


class UploadAccepted(BaseModel):
    """A database that parsed. Nothing has been replaced yet."""

    file_name: str


# --- People -----------------------------------------------------------------

class UserAccount(BaseModel):
    """Someone the machine knows.

    Never carries a password, hashed or otherwise. The credentials used to be
    two rows of the options table, which meant /ws/options handed the admin
    password to the browser in plain text on every settings load.
    """

    id: int
    name: str = ""
    role: Role = "guest"
    #: Whether one is set, which is all a screen needs to show a placeholder
    #: rather than an empty box.
    has_password: bool = False
    #: The same, for a PIN. An administrator sets and clears one and can never
    #: read it back, which is the whole of what a hash is for.
    has_pin: bool = False
    #: A staff account made ahead of the person it is for, with neither secret
    #: set. Until they claim it there is no way into it -- and no secret
    #: standing in the way of whoever claims it first, which is why the people
    #: page says so out loud rather than leaving it to be inferred from two
    #: false flags above.
    awaiting_setup: bool = False
    #: Optional and unused: nobody logs in with it and nothing is sent to it.
    email: str = ""
    #: The same, for a telephone number.
    phone: str = ""
    photo: str = ""
    #: Pounds, and 0 for somebody who did not say. Only the blood-alcohol
    #: estimate reads either of these.
    weight_lb: float = 0
    sex: Sex = ""
    #: Their own answer about the board on the wall. The bar's is
    #: `wall_shows_names`, and either being no is no.
    hide_on_wall: bool = False
    created_at: int = 0
    #: Last login or swipe. What "clear out last night's guests" sorts on.
    last_seen: int = 0


class PourLine(BaseModel):
    """One ingredient that actually left a bottle, and how much of it."""

    ingredient_id: int = 0
    name: str = ""
    ml: float = 0
    #: Percent, as the catalogue had it when this poured. Falls back to what
    #: the catalogue says now for a row written before that was recorded.
    abv: float = 0
    #: What it cost, at the price of the bottle that was loaded at the time.
    cost: float = 0
    #: Whether that figure is real. False means nobody has priced the bottle,
    #: and `cost` is 0 because it is unknown rather than because it was free.
    cost_known: bool = False


class PourEntry(BaseModel):
    """One act of the machine pouring, as a person would read it back."""

    id: int
    time: int = 0
    #: 0 when the recipe has since been deleted, or there never was one.
    drink_id: int = 0
    #: What it was called at the time. Blank means a shot or a custom mix --
    #: the id cannot tell you that, because deleting a recipe clears it.
    drink_name: str = ""
    size_ml: int = 0
    #: Who it was poured for. 0 and blank when nobody had swiped a glass,
    #: which is an ordinary thing rather than a gap.
    user_id: int = 0
    user: str = ""
    #: The glass it went into, as it is labelled.
    glass: str = ""
    ingredients: List[PourLine] = Field(default_factory=list)
    #: What the whole pour cost. 0 with `cost_known` false means at least one
    #: of its ingredients has no price on it, so the figure would be a
    #: understatement dressed up as a total.
    cost: float = 0
    cost_known: bool = False


class PourHistory(BaseModel):
    """Drinks poured, newest first."""

    pours: List[PourEntry] = Field(default_factory=list)
    #: Whether older pours were left behind by the limit.
    more: bool = False
    #: What the pours in this list cost, added up.
    cost: float = 0
    #: How many of them had a price on every ingredient. Anything less than
    #: the length of the list means `cost` is a floor, not a total, and the
    #: screen has to say so rather than presenting it as the bill.
    priced: int = 0


class AccountClaim(BaseModel):
    """Somebody finishing an account that was made for them.

    An administrator can add a staff member to the rota before they arrive,
    without inventing a password to read out across a room. What is left is an
    account with no way into it, and this is how the person it belongs to
    closes that: they say who they are and choose the secrets.

    Honest about what it costs. Until it is claimed, the name is the whole of
    what stands between an account and whoever types it -- so the window is as
    short as the bar makes it, the people page says which accounts are in this
    state, and the first claim ends it.
    """

    name: str = ""
    password: str = ""
    #: Optional here, unlike the password: a PIN is what makes a wristband a
    #: login, and somebody who has not been handed one has nothing to set it
    #: for yet. They can add one later on their own account page.
    pin: str = ""


# --- How drunk, roughly -----------------------------------------------------

class BacEstimate(BaseModel):
    """A guess, and everything needed to present it as one.

    Deliberately carries its own assumptions rather than leaving a screen to
    remember them. A figure worked out from somebody's stated weight and a
    figure worked out from a default 140 lb man are different claims, and the
    only thing that can tell them apart is this model.

    See bartendro/bac.py for what the number is and is not.
    """

    #: Percent blood alcohol, e.g. 0.042.
    bac: float = 0
    #: In US standard drinks -- 14 g of ethanol each.
    drinks: float = 0
    ethanol_g: float = 0
    #: Hours until the model reaches zero, if they stop now.
    sober_in_hours: float = 0
    #: True when the figure rests on the default build rather than on
    #: anything this person said. The screen has to show this.
    assumed_weight: bool = False
    assumed_sex: bool = False
    #: The build it was actually worked out against, assumed or not.
    weight_lb: float = 0
    sex: Sex = ""
    #: How many pours went into it, so "0.00" can be told from "nothing yet".
    pours: int = 0
    #: When the last of them was. 0 for none.
    last_pour: int = 0


class UserBac(BacEstimate):
    """The same, for somebody else, on the people page."""

    user_id: int = 0
    name: str = ""
    photo: str = ""


class BarBac(BaseModel):
    """Everyone the machine has poured for tonight, sorted by the estimate."""

    people: List[UserBac] = Field(default_factory=list)


# --- Vessels ----------------------------------------------------------------

class Vessel(BaseModel):
    """A thing that holds liquid, and whatever is known about it.

    One shape, because there is one table -- see model/vessel.py. A glass in
    somebody's hand and a jug on pump 3 differ in what is *true* of them, not
    in what they are, and a mason jar is both on different evenings.

    There were two of these, `Glass` and `Container`, and they were projections
    of the same row with overlapping fields and different names. Keeping them
    apart meant deciding which one a vessel was before it could be described,
    and that question has no answer for a jug on the shelf: it holds two litres
    of orange juice and nobody is drinking out of it. It also made a listing
    that spans both -- the pumps, the shelf, the sink and the bin on one page
    -- impossible to type.

    So most of this is blank most of the time, and that is the honest reading
    rather than a compromise. A tumbler has no ingredient; a spirit bottle has
    nobody holding it. **Which fields are filled in is what says where a vessel
    is**, and nothing stores that: a `dispenser_id` means it is on a pump,
    `held_by` means somebody has it, `service` says whether it is in
    circulation at all, and none of the three is written down as a role.
    """

    id: int
    #: As the reader reports it. One tag is one vessel.
    nfc_uid: str = ""
    #: What is written on it, if anything -- "7", "the big jug", "gin 2".
    label: str = ""
    #: The shape it is, or 0 for one nobody gave a shape. Only a default for
    #: the figures below and a way to group a list by shape.
    type_id: int = 0
    type_name: str = ""
    #: Filled to the brim, in ml, or **null for one nobody has measured**.
    #: Null is what stops a pump counting and what stops a pour being capped:
    #: an unmeasured vessel is unlimited, and never reads empty because of
    #: what is in it. Not 0, which would be a vessel that holds nothing.
    capacity_ml: Optional[float] = None
    created_at: int = 0

    # --- in circulation, or not ----------------------------------------------

    #: "in", "washing" or "gone". Kept rather than deleted whatever the
    #: answer, so the pours attributed to it stay attributed.
    service: str = "in"
    #: Whoever is drinking out of it, or null. A claim nobody released goes
    #: stale on its own rather than following the vessel into the dishwasher.
    held_by: Optional[UserAccount] = None
    claimed_at: int = 0
    #: The last drink poured into it, for recognising a glass by what is in
    #: it. Blank once nobody is holding it: a glass back on the shelf is stock
    #: rather than somebody's drink.
    last_drink: str = ""

    # --- what is in it, for one with a tube in it ----------------------------

    #: Which pump it is standing on, or 0 for one that is not.
    dispenser_id: int = 0
    #: What it holds. 0 for one nobody has said, which is every drinking glass.
    ingredient_id: int = 0
    ingredient_name: str = ""
    #: What is believed to be left, counted down from a fill rather than
    #: measured.
    remaining_ml: float = 0
    #: How much actually went in at the last fill, which is not the capacity:
    #: three litres in a four-litre jug is a fill of 3000. What the cost below
    #: is divided by, so a part-filled vessel prices correctly.
    filled_ml: float = 0
    #: What its contents cost. Separate from the ingredient's price because two
    #: pumps of the same gin can have been bought at different prices.
    cost: float = 0
    #: When it was last filled up. 0 for never.
    filled_at: int = 0
    #: Under this much left it reads as low; at or under the second it reads as
    #: empty. Both in ml, both 0 for the house rule -- which is a fraction of
    #: the capacity and a small figure for the dregs a pump cannot reach. Here
    #: because both are facts about a physical vessel: what a tube leaves
    #: behind depends on the shape of the bottom, and how much warning is
    #: useful depends on how fast the bar gets through it.
    low_ml: float = 0
    out_ml: float = 0
    #: The two figures actually in force: what the bar said, or the house rule
    #: where it said nothing. Sent because a screen showing a blank box has to
    #: say what the blank means, and the alternative was the fraction and the
    #: dregs figure copied into the browser to be worked out a second time --
    #: two places to change one rule. See `thresholds` in levels.py.
    #:
    #: Both null for a vessel nobody has measured, because the low figure is a
    #: fraction of a capacity there is not one of. This used to read "low at
    #: 0 ml, empty at 30 ml" -- a confident answer about a vessel whose level
    #: is explicitly not tracked.
    low_at_ml: Optional[float] = None
    out_at_ml: Optional[float] = None


class VesselList(BaseModel):
    vessels: List[Vessel] = Field(default_factory=list)


class VesselDraft(BaseModel):
    """A vessel being entered or corrected. An absent field is left as it was.

    One draft for both halves, following `Vessel`. A glass is entered with a
    size and a shape and a bottle with those plus what it holds, and which
    fields a given screen sends is that screen's business rather than a reason
    for two shapes.
    """

    #: As the reader reports it. Normalised on the way in, so two readers that
    #: disagree about case still find the same vessel.
    nfc_uid: str = ""
    label: str = ""
    #: What it holds. 0 clears it.
    ingredient_id: int = 0
    #: What shape of thing it is. 0 clears it. A shape's figures are stamped on
    #: when a vessel is entered, so naming one here only fills in the blanks --
    #: it does not resize a jug somebody has measured.
    type_id: int = 0
    #: Null unmeasures it, which is the only way to take a size back off.
    capacity_ml: Optional[float] = None
    #: Where it reads low and where it reads empty, in ml. 0 for the house rule.
    low_ml: float = 0
    out_ml: float = 0
    #: One of "in", "washing", "gone".
    service: str = "in"
    #: How many to enter, for a case of the same bottle arriving at once. Only
    #: on the way in, and only without a tag: a tag names one bottle, so a
    #: second one carrying it is a contradiction rather than a second bottle.
    #: The cap is a guard against a typo in a number field, not an opinion
    #: about how much stock a bar keeps.
    count: int = Field(default=1, ge=1, le=99)
    #: Fill each one as it is entered. A bottle somebody is carrying to the
    #: machine is a full bottle, and the price is stamped on in the same act --
    #: see `_fill_up`, which is what this runs.
    fill: bool = False


class VesselFill(BaseModel):
    """What went into a vessel.

    How much, and of what. Never what it cost: that is the ingredient's price
    per millilitre times the amount, worked out at the moment of filling and
    stamped onto the vessel, so re-pricing the gin next month does not rewrite
    what is standing on pump 3 tonight. There was a `cost` here and it was the
    way the whole bottle's price got attached to half a bottle's worth.

    Everything optional, because the everyday act is a bottle put on a pump and
    that needs no body at all: a bottle is full, at the catalogue's rate.

    `volume_ml` is what actually went in, not what the vessel holds. Three
    litres in a four-litre jug is a fill of 3000, and the price is against
    that; against the capacity is what made a part-filled jug price a quarter
    cheap.
    """

    #: What went in. 0 or absent fills it to the top, which is the everyday
    #: act: a vessel is scanned because somebody has just filled it.
    volume_ml: float = 0
    #: True adds to what is in it rather than replacing, which is a jug being
    #: topped up: an absent `volume_ml` then means "to the top" -- the capacity
    #: less what is already in it -- rather than a capacity on top of it.
    #:
    #: What is already in there keeps the rate it was stamped with, and what is
    #: going in gets the catalogue's rate now, so a top-up is genuinely a blend
    #: of two prices. It is against a counted number rather than a measured
    #: one, so it inherits whatever drift is in `remaining_ml`; fine for a
    #: price, and the screen shows the arithmetic rather than implying it.
    top_up: bool = False
    #: What it is being filled with, for a vessel being repurposed. 0 leaves
    #: whatever it held, which is the ordinary case: a jug that is always
    #: orange juice should not be asked every time.
    ingredient_id: int = 0


class VesselScan(BaseModel):
    """A vessel held against the reader, and what that tap is for.

    Keyed by the tag rather than by a row id, for the reason a glass is: the
    tag is what the caller has, since it came off the bottle in their hand a
    moment ago.
    """

    nfc_uid: str
    #: Which pump to stand it on. 0 fills it up where it already is, which is
    #: the everyday act -- a bottle runs out and the same vessel comes back.
    dispenser_id: int = 0
    #: What is going on that pump, for one nobody has stocked yet. Asked for
    #: only when neither the pump nor the vessel already says, and then it
    #: wins over both: being told outright beats either inference.
    ingredient_id: int = 0
    #: Put it back holding what it held, rather than declaring it full. For the
    #: jug that came off half an hour ago and is going back on. Ignored for a
    #: tag the machine has not seen, which has nothing to put back.
    as_found: bool = False


#: What a tag stands for. One number means one thing; see model/tag.py.
#:
#: Two, not three. A tag on a jug is a tag on a vessel, and whether that vessel
#: is standing on a pump is a question for the dispensers rather than for the
#: tag -- see model/vessel.py.
TagKind = Literal["vessel", "band"]

#: What a *guest* may turn an unknown tag into, which is not the same list. A
#: bottle is entered by somebody behind the bar who knows which pump they are
#: standing at, so it is never offered at the welcome screen.
ClaimableKind = Literal["vessel", "band"]

#: "bottle" rather than "container", which was the second word for the thing
#: this table holds. It is the on-screen word too, which the others here are
#: not -- a guest never reads any of these, but somebody debugging a reader
#: does, and "bottle" is what they would say out loud.
ScanStatus = Literal["unknown", "unclaimed", "claimed", "person", "needs_pin",
                     "bottle"]


class ScanResult(BaseModel):
    """What a swipe of a tag turned out to mean.

    The screen does something different for each:

      unknown    nothing carries that tag. Somebody has to say what it is,
                 which `kinds` below says whether it can even be asked.
      unclaimed  a glass nobody is holding. Ask who this is -- the welcome
                 screen -- and claim it for them.
      claimed    a glass with somebody's name on it. They are now logged in,
                 and whatever they pour is logged to them.
      person     a wristband, and its wearer is now logged in. A band says who
                 and nothing about what they are drinking out of.
      needs_pin  a wristband belonging to somebody who logs in with one. The
                 band is the username; the PIN is the part that proves it.
      bottle     a vessel that holds an ingredient. Nobody is logged in and
                 nothing is claimed: it is a bottle, and saying so is the whole
                 answer. What a bar does with one happens on the dispensers
                 page, where somebody knows which pump they are stocking.
    """

    status: ScanStatus
    #: The tag that was read, whether or not anything carries it.
    nfc_uid: str = ""
    #: What the tag is on, when it is on anything. One field, because there is
    #: one shape -- and `status` above already says which of the answers this
    #: is, so a second field only ever repeated it.
    vessel: Optional[Vessel] = None
    #: Whose band it is, for the two band answers. Carried on `needs_pin` as
    #: well, so the screen can say whose PIN it is asking for.
    person: Optional[UserAccount] = None
    #: What this bar would let an unknown tag become: "glass", "band", both,
    #: or neither. With one, the screen assumes it; with both it has to ask,
    #: because only the person holding it knows which they are holding.
    kinds: List[ClaimableKind] = Field(default_factory=list)
    #: Who this browser now is. Nobody, unless a glass or a band said so.
    session: Session = Field(default_factory=lambda: Session(authenticated=False))


# --- Reports ----------------------------------------------------------------

class Tally(BaseModel):
    count: int = 0
    volume_ml: int = 0


class DrinkTally(BaseModel):
    drink_id: int
    name: str
    count: int = 0
    volume_ml: int = 0


class IngredientTally(BaseModel):
    ingredient_id: int
    name: str
    count: int = 0
    volume_ml: int = 0
    #: What was poured of it, at the prices it was poured at.
    cost: float = 0
    #: Whether every pour of it could be priced. False means `cost` is a
    #: floor, and the screen has to say so rather than call it a total.
    cost_known: bool = False


class Bucket(BaseModel):
    """One column of a chart: a slice of time and what went through it.

    Replaces a list of dates, because a party happens inside one of them --
    a chart of "15 September: 60 drinks" says nothing about a night, and the
    same shape has to serve both a wall display watching the last few hours
    and a report covering a month.
    """

    #: Seconds since the epoch, at the start of the slice. The caller formats
    #: it, because only the caller knows what timezone the reader is in.
    at: int
    count: int = 0
    volume_ml: int = 0


#: How wide each bucket is. Reported rather than inferred, so a screen can
#: label an axis without measuring the gaps between points.
Granularity = Literal["hour", "day"]


class UserTally(BaseModel):
    """Somebody, and what they have got through.

    Never public. Counting drinks by name is the whole of what the dashboard
    on the wall must not do.
    """

    user_id: int
    name: str = ""
    photo: str = ""
    count: int = 0
    volume_ml: int = 0
    cost: float = 0
    cost_known: bool = False


class PourReport(BaseModel):
    """Everything poured in a period, by drink, by ingredient and by day."""

    #: Seconds since the epoch, so a caller converts in its own timezone.
    begin: int
    end: int
    drinks: Tally = Field(default_factory=Tally)
    #: Counted apart from drinks: a night's service is not fifteen test shots.
    shots: Tally = Field(default_factory=Tally)
    top_drinks: List[DrinkTally] = Field(default_factory=list)
    top_ingredients: List[IngredientTally] = Field(default_factory=list)
    #: Who drank it. Absent from the public dashboard, which is the point of
    #: there being two of them.
    top_users: List[UserTally] = Field(default_factory=list)
    #: How many different people were served. 0 where nobody swiped.
    people: int = 0
    #: The period as a chart, gaps included. Replaces `by_day`, which could
    #: only ever say "15 September: 60 drinks" about an evening.
    series: List[Bucket] = Field(default_factory=list)
    bucket: Granularity = "hour"
    #: How many buckets each one spans, for a period too long to draw a day at
    #: a time. 1 unless the window runs to months.
    bucket_span: int = 1
    #: What the whole period cost, at the prices things were poured at.
    cost: float = 0
    #: Whether everything in it could be priced.
    cost_known: bool = False


class TrendingDrink(BaseModel):
    drink_id: int
    name: str
    count: int = 0


class Trending(BaseModel):
    """What is being poured lately. Public, so the kiosk can ask."""

    begin: int
    end: int
    drinks: List[TrendingDrink] = Field(default_factory=list)


class RecentPour(BaseModel):
    """One drink, as the room would tell it: who, what, and how long ago.

    The screen turns `at` into "just now" rather than a clock time. Nobody
    reading a wall across a party is doing arithmetic on timestamps, and a feed
    is about recency rather than about when.
    """

    #: Whoever it was poured for, or "" for a pour nobody claimed a glass for.
    #: The screen says "somebody" for those, which is what actually happened.
    name: str = ""
    #: Their picture, on the same terms as the name and blank whenever the name
    #: is: a face is how a room recognises somebody quicker than a word. Joined
    #: from the account rather than stored on the pour, so changing it changes
    #: it on an hour-old drink too -- see the query in report.py.
    photo: str = ""
    drink: str = ""
    #: Seconds since the epoch.
    at: int = 0


class PublicDashboard(BaseModel):
    """What may go on a screen the whole room can see.

    An allowlist with a rule behind it, not a trimmed copy of the report: a
    guest may see what the bar is pouring and how the night is going, and may
    not see how much of which bottle is left, or what any of it cost.

    **Names are here now, and only in `recent`.** The rule used to be "no
    names at all", which is the right default and was the wrong answer for the
    one thing the room actually wants from a wall: a feed of what is being
    poured, by name, as it happens. A bar that announces "Bob ordered a
    Tequila Sunrise" is doing on a screen what a bartender does out loud, and
    the party is the audience either way.

    What stays out is unchanged and is the part that was never about the
    party: per-ingredient volumes, which say how the bar is stocked, and
    money. And nothing here says how much anybody has had -- `recent` is a
    handful of the newest pours, not a tally per person, so the wall cannot be
    read as a running count of who is drunk. A bar that does not want names on
    a wall does not hang the wall display.

    The one aggregate that crosses the old line is total volume, which is a
    party statistic rather than a stocking one: it says the night is going well
    and nothing about which bottle to hide.
    """

    begin: int
    end: int
    #: Everything the pumps ran for, which is what a guest means by "drinks".
    poured: Tally = Field(default_factory=Tally)
    #: The same split the reports use, because fifteen test shots while
    #: stocking are not fifteen drinks.
    drinks: Tally = Field(default_factory=Tally)
    shots: Tally = Field(default_factory=Tally)
    #: How many different people, as a number. Never a list.
    people: int = 0
    #: Ordered by how often, most first. The wall names only the first of
    #: them; the length is kept so a tie can be spotted and the admin board
    #: has the same figures to work from.
    top_drinks: List[TrendingDrink] = Field(default_factory=list)
    #: The newest pours, newest first. What makes the wall a live feed rather
    #: than a set of totals that happen to move.
    recent: List[RecentPour] = Field(default_factory=list)
    series: List[Bucket] = Field(default_factory=list)
    bucket: Granularity = "hour"
    bucket_span: int = 1


class DebugCounts(BaseModel):
    drinks_poured: int = 0
    shots_poured: int = 0


class DebugSystem(BaseModel):
    hostname: str = ""
    python: str = ""
    platform: str = ""
    uptime_seconds: Optional[int] = None
    load: Optional[List[float]] = None
    disk_free_mb: Optional[int] = None


class DebugInfo(BaseModel):
    """The machine's own account of itself, for when it is misbehaving."""

    version: str = ""
    state: str = "unknown"
    startup_error: str = ""
    software_only: bool = False
    dispensers: int = 0
    dispenser_positions: int = 0
    startup_log: str = ""
    log: str = ""
    log_path: str = ""
    counts: DebugCounts = Field(default_factory=DebugCounts)
    system: DebugSystem = Field(default_factory=DebugSystem)


# --- Ingredients ------------------------------------------------------------

ShareMode = Literal["and", "or", "and_or"]

#: How a recipe amount is written down. Parts are a ratio and mean nothing
#: on their own; the rest are absolute.
UnitName = Literal["parts", "ml", "oz", "dash", "pcs"]


class IngredientComponent(BaseModel):
    """One thing that goes into a mix, as a share rather than an amount.

    Rows sharing a group are related, and share_mode says how: "and" needs all
    of them, "or" takes the first that is loaded, "and_or" divides the share
    between whichever are there. Group zero stands alone.
    """

    component_id: int
    parts: float = 1
    share_group: int = 0
    share_mode: ShareMode = "and"
    sequence: int = 0


class Ingredient(BaseModel):
    """A row in the catalogue: anything that can go in a drink."""

    id: int
    #: Ready to show: "Lemon Juice". Never carries braces.
    name: str = ""
    #: The same name with its optional words dropped: "Lemon".
    short_name: str = ""
    #: As stored, braces and all: "Lemon {Juice}". Only the editor wants this.
    name_pattern: str = ""
    brand: str = ""
    desc: str = ""
    abv: int = 0
    #: What it tastes of, which is what the pour arithmetic reads. See
    #: model/ingredient.py.
    character: int = 0
    #: What kind of bottle it is, which is what the shelf says: alcohol, mixer,
    #: bitters or garnish. A different question from the one above -- Campari
    #: tastes bitter and is not a bottle of bitters.
    type: int = 0
    #: Nobody pumps this one -- an egg white, or a bottle on the bar that is
    #: not plumbed in. Its character still counts towards the drink's balance.
    external: bool = False
    image_light: str = ""
    image_dark: str = ""
    #: What this sits under; 0 for none. Any ingredient may hold others.
    parent_id: int = 0
    #: Preference order among siblings; lowest is reached for first.
    substitute_rank: int = 0
    #: Cleared for a bottle that should never stand in for its category.
    can_substitute: bool = True
    #: Kept off the shots list by hand, for the bottles no rule catches: the
    #: syrup that happens to be 20%, the liqueur that belongs in a drink and
    #: nowhere near a glass on its own.
    exclude_from_shots: bool = False
    #: What it is made from, when it is made rather than poured.
    components: List[IngredientComponent] = Field(default_factory=list)

    #: The bottle standing on the machine: what it holds and what it cost.
    #: 0 for either means nobody has said, and nothing can be priced.
    bottle_ml: float = 0
    bottle_cost: float = 0
    #: When that price was last set. 0 for never.
    bottle_priced_at: int = 0
    #: The division, done once here so no screen has to guess what 0 means.
    #: 0 with `priced` false is "nobody has said", not "free".
    cost_per_ml: float = 0
    priced: bool = False


class SavedId(BaseModel):
    """The row that was written, whether it was new or not."""

    id: int


class BulkSaved(BaseModel):
    saved: int


class ImageSaved(BaseModel):
    """Where the picture ended up, ready to put in an <img src>."""

    url: str


class ShotOption(BaseModel):
    """One bottle a guest could have a shot of, straight.

    Spirits only: the mixers are plumbed into the same machine and nobody
    walks up to it for a shot of cranberry juice.
    """

    ingredient_id: int
    #: As it should be read out on a menu, not as it is filed.
    name: str
    #: False when the bottle is empty or no pump answers for it. Listed
    #: anyway, greyed out: "we have that but it has run out" is an answer, and
    #: a bottle vanishing off the list looks like the machine forgetting it.
    available: bool = True
    #: The bottle, as the catalogue has it. Either variant may be blank and
    #: the other stands in; both blank falls back to a drawn glass.
    image_light: str = ""
    image_dark: str = ""


class ShotList(BaseModel):
    """Everything pourable on its own, in dispenser order."""

    shots: List[ShotOption] = Field(default_factory=list)
    #: What one comes to, in ml, so a screen can say so before pouring.
    shot_size_ml: int = 0


class Sound(BaseModel):
    """One clip the machine could be told to play."""

    #: Where it is served from, and what an option holds to choose it.
    url: str
    #: The filename, which is what somebody recognises it by weeks later.
    name: str
    #: False for the clips that ship with the build. Those come back with the
    #: next deploy, so offering to delete one would be a lie.
    uploaded: bool


class SoundList(BaseModel):
    """Everything this machine could play, shipped and uploaded together."""

    sounds: List[Sound]


# --- Drinks -----------------------------------------------------------------

class IngredientRef(BaseModel):
    """An ingredient named in passing: what was poured, or what it was made of."""

    ingredient_id: int
    name: str = ""
    short_name: str = ""


class MadeFrom(IngredientRef):
    """One part of a mix built in the glass, with its share of the line."""

    ml: float = 0


class DrinkStep(BaseModel):
    """One instruction in a recipe's method."""

    id: int
    seq: int = 0
    text: str = ""


class ProductChoice(BaseModel):
    mode: Literal['any', 'prefer', 'exact']
    preferred: int = 0
    alternatives: List[int] = Field(default_factory=list)
    guest_alternatives: List[int] = Field(default_factory=list)


class MergeProducts(BaseModel):
    source: int
    target: int


class DrinkIngredient(BaseModel):
    """One line of a recipe: an ingredient, how much, and who delivers it."""

    ingredient_id: int
    name: str = ""
    short_name: str = ""
    choice: Optional[ProductChoice] = None
    preferred_name: str = ""
    expected_abv: Optional[float] = None
    #: What the machine will actually pour, when it differs from the recipe.
    poured_as: Optional[IngredientRef] = None
    #: What it is being made from, when nothing on the shelf is it. Separate
    #: from poured_as: standing in for something and being built out of several
    #: things are different facts about a drink.
    made_from: Optional[List[MadeFrom]] = None
    abv: float = 0
    #: What it tastes of; not whether anyone pumps it, and not whether there
    #: is alcohol in it -- that is `abv`, above. Read by the arithmetic that
    #: sizes a pour. "none" means nothing is to adjust this line, which is the
    #: ordinary answer; "alcohol" is a retired value that only an unmigrated
    #: database still reports.
    character: Literal["alcohol", "sweet", "tart", "bitter", "none"] = "none"
    #: What kind of bottle it is. "garnish" is the one the card acts on: it is
    #: listed apart from what the machine pours.
    type: IngredientType = "unknown"
    #: Nobody pumps this one, whatever the recipe says.
    external: bool = False
    value: float = 0
    unit: UnitName = "parts"
    #: Ready to read, e.g. "2 dashes".
    amount: str = ""
    #: Null for parts before a size is chosen, and for garnishes.
    ml: Optional[float] = None
    #: Who delivers this: the pump, a person by design, or nobody.
    role: Literal["machine", "hand", "missing"] = "missing"
    dispensed: bool = False
    #: True for both "hand" and "missing". Superseded by role.
    manual: bool = True
    #: What the recipe itself says, as against what the machine can do with it
    #: tonight. Every other flag here is worked out from the bottles that
    #: happen to be loaded; this one is the line as it was written down, and it
    #: is what the editor has to read to show the recipe back unchanged.
    by_hand: bool = False
    step_id: Optional[int] = None
    #: The old payload called every amount `parts`. Superseded by value/unit.
    parts: float = 0


class Drink(BaseModel):
    id: int
    name: str = ""
    desc: str = ""
    #: The menu section's name, its id, and where the section sits.
    style: str = ""
    style_id: int = 0
    style_rank: int = 0
    #: Whether that section is on the menu. An unfiled drink is always True:
    #: what governs those is the Other heading's own setting.
    style_shown: bool = True
    #: Position within the section.
    sort_order: int = 0
    #: Can it be poured right now, given what is loaded.
    available: bool = False
    #: Is it on the menu at all -- an editorial choice, not a hardware fact.
    on_menu: bool = False
    #: Names of the ingredients that make it unpourable.
    unavailable_because: List[str] = Field(default_factory=list)
    pantry_missing: List[str] = Field(default_factory=list)
    sugg_size: int = 0
    pour_count: int = 0
    image_light: str = ""
    image_dark: str = ""
    ingredients: List[DrinkIngredient] = Field(default_factory=list)
    steps: List[DrinkStep] = Field(default_factory=list)
    #: How many of the steps above happen before the machine pours. Those are
    #: preparation -- a shaker under the spout, ice in it -- and the rest are
    #: finishing. 0 means it pours first, which is what most drinks do.
    steps_before_pour: int = 0


class DrinkStyle(BaseModel):
    """A section of the menu, with how many drinks are filed under it."""

    id: int
    name: str = ""
    sort_order: int = 0
    drinks: int = 0
    #: Whether the menu draws it. Off takes its drinks off the menu with it,
    #: there being nowhere else they appear -- which is what makes hiding a
    #: section different from deleting one, and worth a switch of its own.
    shown: bool = True


class Poured(BaseModel):
    """A drink that was actually made."""

    ok: Literal[True] = True
    #: What went through the pumps, after any substitution or mixing.
    ml: float = 0


class Deleted(BaseModel):
    deleted: int


class BulkUpdated(BaseModel):
    updated: int


class Unfiled(BaseModel):
    """How many drinks lost their section when it was deleted."""

    unfiled: int


class Arranged(BaseModel):
    arranged: int


# ============================================================================
# Requests
# ============================================================================
#
# What the endpoints accept, declared the same way as what they answer with.
# Bodies used to be read straight off `request.json` with `.get()` and a cast
# per field, so the shape a caller had to send was only discoverable by reading
# the view -- and frontend/src/types.ts described it from memory.
#
# Two conventions, both the mirror of the response rules above:
#
#   - a field with a default is genuinely optional for the caller, and stays
#     optional in the generated TypeScript. That is the opposite of a response,
#     where pydantic always writes every field, and it is why
#     scripts/gen-openapi.py marks responses required and leaves these alone.
#   - where a field being *absent* means "leave this as it is", the view asks
#     `model_fields_set` which keys actually arrived rather than comparing the
#     value against a sentinel. A partial update stays partial without any
#     field having to be nullable to say so, which is what keeps the generated
#     TypeScript `parent_id?: number` instead of `parent_id?: number | null`.
#     Null appears only where it is a real value -- a recipe line's `step`.
#
# A body that does not match is a 422 carrying pydantic's own account of what
# was wrong. That is a different failure from the 400s below it: 400 means the
# machine understood the ask and refuses it -- an unknown ingredient, a drink
# over the limit -- while 422 means the request was never the shape the
# contract describes, which is something a generated client cannot send.


class ArrayBody:
    """Mixin for a body that is a JSON array rather than an object.

    spectree hands its validator `request.get_json(silent=True) or {}`, and an
    empty array is falsy, so `[]` arrives as `{}` and is refused as the wrong
    type. An empty list means something at every endpoint that takes one -- it
    is how a mix is unmade, and how a drag that moved nothing is sent -- so it
    is put back before validation rather than being turned into a 422.
    """

    @model_validator(mode="before")
    @classmethod
    def _an_empty_object_was_an_empty_array(cls, value):
        return [] if value == {} else value


# --- Logging in --------------------------------------------------------------

class Credentials(BaseModel):
    """Who you say you are, and what proves it.

    A guest is normally identified by the glass in their hand rather than by
    this. A password is how somebody gets their identity back without the
    glass -- a different tumbler, a phone instead of the tablet, a return visit
    next week -- and how staff and admins log in at all.
    """

    name: str
    password: str = ""


class VesselType(BaseModel):
    """A shape of vessel the bar keeps, and how many of them there are."""

    id: int
    name: str = ""
    #: Stamped onto a vessel when one is entered, and not read again after.
    #: Null for a shape nobody has measured, which leaves the vessels entered
    #: as it unmeasured rather than stamping a 0 on them.
    capacity_ml: Optional[int] = None
    #: Where a vessel of this shape reads as low and as empty, in ml. Stamped
    #: on with the capacity, and only meaningful once it is on a pump. 0 for
    #: the house rule, which is a fraction of the capacity and a small figure
    #: for the dregs a tube cannot reach.
    low_ml: float = 0
    out_ml: float = 0
    #: How many of this shape are where. A glass in somebody's hand is in
    #: circulation but not available, which is the distinction a bar wondering
    #: whether it has enough actually cares about.
    on_shelf: int = 0
    in_hand: int = 0
    washing: int = 0
    gone: int = 0
    #: Standing on a pump, which is neither on the shelf nor in a hand.
    on_pump: int = 0
    #: Glasses somebody could drink out of: the three above, less the broken
    #: ones. Not the ones standing on pumps, which a shape can also be used
    #: for and which the dispensers page counts instead.
    total: int = 0


class VesselTypeDraft(BaseModel):
    """A shape being named or re-measured."""

    name: str = ""
    #: Null for a shape nobody has measured.
    capacity_ml: Optional[int] = None
    #: Where one of these reads as low and as empty. 0 for the house rule.
    low_ml: float = 0
    out_ml: float = 0


class VesselTypeList(BaseModel):
    types: List[VesselType] = Field(default_factory=list)


class ServiceScan(BaseModel):
    """Where a glass is going: back on the shelf, to the sink, or to the bin.

    Keyed by the tag rather than by a row id, because the tag is what the
    caller has -- it came off the glass in their hand a moment ago.
    """

    nfc_uid: str
    #: One of "in", "washing", "gone".
    service: str
    #: Whether a tag the machine has never seen is a glass. False refuses it,
    #: which is the default, because a number nobody has entered says nothing
    #: about what it is stuck to -- a new glass, a wristband, a bottle, or a
    #: travelcard in somebody's back pocket all read the same. Somebody has to
    #: look at the thing and say.
    enter: bool = False
    #: The shape it is, for one being entered. 0 is a glass nobody has
    #: measured, which is a real answer for a bar that keeps no shapes -- and
    #: the reason this is asked for at all is that a glass entered without one
    #: can never have a pour refused for being too big.
    type_id: int = 0


class Tag(BaseModel):
    """One tag, and the one thing it means to this bar."""

    id: int
    #: As the reader reports it: uppercase, no separators.
    uid: str = ""
    kind: TagKind = "vessel"
    #: The vessel it is stuck to, for a vessel tag. 0 otherwise.
    vessel_id: int = 0
    vessel_label: str = ""
    #: Whose band it is, for a band. 0 otherwise.
    user_id: int = 0
    user_name: str = ""
    #: A retired tag keeps its history and stops answering. It also stops
    #: holding its number, so the same sticker can be entered again.
    retired: bool = False
    created_at: int = 0


class TagReaderDevice(BaseModel):
    """One input device that looks like a tag reader, by name."""

    name: str = ""
    path: str = ""


class TagReader(BaseModel):
    """What this machine is reading tags with, if anything.

    Worth a screen of its own because the usual failure is silent and the
    usual cause is a name. A reader is a keyboard as far as the machine is
    concerned and is found among the input devices by what it calls itself;
    the one on the bar reports as "ARM CM0 USB HID Keyboard", which says
    nothing about NFC. Somebody whose tags do nothing has no way to tell a
    reader that was never found from one that is found and silent.
    """

    #: Whether the server has got as far as looking. False only in the moment
    #: before startup finishes.
    looked: bool = False
    #: Whether one was found, opened and is being read.
    running: bool = False
    #: What it calls itself, and where it is.
    name: str = ""
    path: str = ""
    #: Why there is none, in a sentence rather than a code.
    why: str = ""
    #: The name fragments searched for, so somebody can see why theirs was
    #: missed and what to set BARTENDRO_SCANNER_NAME to.
    hints: List[str] = Field(default_factory=list)
    #: Readers attached right now, whether or not this machine is reading one.
    #: A device here while `running` is false is the interesting case: it was
    #: plugged in after the server started, and a restart is what picks it up.
    attached: List[TagReaderDevice] = Field(default_factory=list)


class TagList(BaseModel):
    tags: List[Tag] = Field(default_factory=list)


class BandEnrolment(BaseModel):
    """A tag, and whose wristband it is going to be.

    A band is an identifier and never an authorisation: it says who, the same
    way a name badge does, whether the account it names is a guest's or an
    administrator's. What follows from being identified is the account's own
    business -- a guest is simply in, and staff are asked for the PIN that
    proves the band is theirs.

    Which is why staff do not claim one the way a guest does. A guest claims a
    band by typing a name, and a name is not evidence; letting that reach a
    staff account would make the band the whole of the proof. So somebody
    already behind the bar hands it over instead.
    """

    nfc_uid: str
    user_id: int
    #: A PIN to set on the way past, for a staff account that has none yet.
    #:
    #: Without one their band identifies an account that cannot be proved, so
    #: tapping it does nothing -- which is a band that does nothing, discovered
    #: at the reader. Asked for here instead, at the moment it is needed.
    #:
    #: Administrators only, and enforced at the endpoint rather than here:
    #: setting somebody's PIN is granting a way into their account, and staff
    #: handing out bands must not be able to grant themselves an admin's.
    pin: str = ""


class PinLogin(BaseModel):
    """A PIN, and optionally the tag it is being offered for.

    Two jobs, because they are the same act. With a `nfc_uid` it finishes what
    tapping a staff wristband started: the band said who, and this proves it.
    Without one it is somebody already logged in reaching for something
    personal -- their own blood-alcohol estimate, or their own details -- and
    proving that the glass in their hand is theirs.
    """

    #: Blank means "the person already logged into this browser".
    nfc_uid: str = ""
    pin: str


class VesselClaim(BaseModel):
    """Who is picking this glass up.

    A name that is already known claims the glass for that person -- a regular
    coming back, or somebody who put their glass down and picked up another.
    A name nobody has used yet makes a guest.
    """

    #: The glass they are holding, as it was read. A tag the machine has never
    #: seen becomes a glass, if the bar allows that.
    nfc_uid: str
    #: What the tag is stuck to. Asked of the guest only when the bar has both
    #: kinds switched on and the machine has never seen this tag -- with one
    #: kind on there is nothing to ask. A bottle is not among them: those are
    #: entered by somebody who knows which pump they are standing at.
    kind: ClaimableKind = "vessel"
    name: str
    #: Taken at the tablet. A URL under the uploads directory, as drink and
    #: ingredient pictures are.
    photo: str = ""
    #: Optional, and what it buys is privacy rather than access: tapping still
    #: logs them straight in, and the PIN is asked for only when reaching their
    #: own BAC or their own details. A guest who sets none sees no change.
    pin: str = ""
    #: Optional, and asked for only if the bar has turned the field on.
    email: str = ""
    phone: str = ""
    #: Both feed the blood-alcohol estimate and nothing else. Skipping them
    #: still gets a number, worked out against a default build.
    weight_lb: float = 0
    sex: Sex = ""


class ProfileUpdate(BaseModel):
    """What somebody may change about their own account.

    Not their name and not their role. The name is what they log in with and
    what every pour of theirs is filed under, and the role is the whole of the
    authorisation model -- neither is a thing to let an account holder set on
    their own behalf. Both are an administrator's job, on the people page.

    An absent field is left alone, which is why none of these is required:
    saving an email must not silently clear a password.
    """

    email: str = ""
    phone: str = ""
    #: Pounds. 0 is a deliberate "rather not say" as much as a never-said: it
    #: is how somebody takes the figure back out once they have given it.
    weight_lb: float = 0
    sex: Sex = ""
    #: Keep their name and face off the board on the wall. Theirs to set,
    #: unlike the bar's own `wall_shows_names`.
    hide_on_wall: bool = False
    #: The new password. Blank is not "remove it" -- see `clear_password` on
    #: UserDraft for why an empty string cannot mean that.
    password: str = ""
    #: A new PIN, and the one it replaces. Changing a PIN you have needs the
    #: old one for the same reason changing a password does: whoever picked
    #: your glass up off the bar is already logged in as you. Setting a first
    #: one needs nothing, because there is no secret to ask for.
    pin: str = ""
    current_pin: str = ""
    clear_pin: bool = False
    #: The one they have now, required when they have one at all.
    #:
    #: A guest session is got by tapping a glass, so whoever is holding the
    #: glass is already them -- and without this, picking up somebody's tumbler
    #: would let you change the password that is meant to be how they get their
    #: identity back without it.
    current_password: str = ""


class ScanRequest(BaseModel):
    """A tag, from wherever. The machine cannot tell a reader from a phone
    from curl, which is what makes this testable with no hardware at all."""

    nfc_uid: str
    #: Who the tap is to be taken as coming from. "staff" unless an
    #: administrator says otherwise: "reader" is somebody arriving at the
    #: counter, which is what scripts/tap.sh stands in for on a bench with no
    #: reader, and what a scanner phone must never be able to claim.
    source: Literal["staff", "reader"] = "staff"


class UserDraft(BaseModel):
    """A person being added or changed. An absent field is left as it was.

    Blank is not how a password is removed: the machine never sends the current
    one back, so a screen cannot tell an untouched field from a deliberately
    emptied one. `clear_password` says so out loud instead.
    """

    name: str = ""
    role: Role = "guest"
    password: str = ""
    #: Leave a guest identified only by the glass in their hand. Refused for
    #: staff and admins, who have no other way in.
    clear_password: bool = False
    #: A short secret, set and cleared but never read back. For staff it is how
    #: a wristband becomes a login; for a guest it is what a found glass does
    #: not buy. Blank leaves whatever they have, for the same reason the
    #: password does -- hence `clear_pin` beside it.
    pin: str = ""
    clear_pin: bool = False
    email: str = ""
    phone: str = ""
    weight_lb: float = 0
    sex: Sex = ""
    photo: str = ""


# --- Pouring ----------------------------------------------------------------

class PourRequest(BaseModel):
    """How much of what to put in the glass."""

    #: Keyed by ingredient id. Names are still accepted as keys so older
    #: clients keep working, but a name stops matching the moment someone
    #: renames an ingredient.
    volumes: Dict[str, float]
    accepted_substitutions: Dict[str, int] = Field(default_factory=dict)
    #: A batch is a deliberate request for a lot of liquid and is exempt from
    #: the everyday per-ingredient ceiling. mixer.MAX_DISPENSE still applies.
    batch: bool = False
    #: Run the pumps at full speed whatever the bar has set, for a pour where
    #: accuracy is not the point -- the glass of water handed to somebody who
    #: has been turned down. It trades a tick's worth of overshoot for time
    #: and can do nothing else; see mixer._pour_speed.
    fast: bool = False


# --- Recipes ----------------------------------------------------------------

class DraftStep(BaseModel):
    """One instruction being written. Blank lines are dropped on save."""

    text: str = ""


class DraftIngredient(BaseModel):
    """One line of a recipe as the editor holds it."""

    ingredient_id: int
    choice: Optional[ProductChoice] = None
    value: float = 1
    unit: UnitName = "parts"
    #: Index into the draft's own steps, or null for the implicit dispensing
    #: step. An index past the end is treated as null rather than refused --
    #: a line can outlive the step it was attached to.
    step: Optional[int] = None
    #: Poured by hand whatever the machine holds.
    manual: bool = False


class RecipeDraft(BaseModel):
    """A whole recipe, replacing whatever is stored under its id.

    Lines and steps are replaced rather than merged: they only mean anything
    together, and half of an edit is a recipe nobody wrote.
    """

    #: 0 creates.
    id: int = 0
    name: str
    desc: str = ""
    #: The menu section by id, 0 for unfiled. Omit to name one with `style`
    #: instead; sending both means the id wins.
    style_id: int = 0
    #: A section by name, matched case-insensitively and created if it is new,
    #: so a recipe can be imported without anyone looking an id up first.
    style: str = ""
    #: Ignored unless the recipe is written in parts, which are a ratio and
    #: need a size before they are a drink. Absolute amounts add up to their
    #: own serving size.
    sugg_size: int = 0
    #: On the menu at all -- an editorial choice, not a hardware fact.
    available: bool = True
    image_light: str = ""
    image_dark: str = ""
    steps: List[DraftStep] = Field(default_factory=list)
    ingredients: List[DraftIngredient] = Field(default_factory=list)
    #: Where the machine pours, counted in steps of the list above. Counted
    #: against the list as sent: blank steps are dropped on the way in, and
    #: this is renumbered to match what was actually stored.
    steps_before_pour: int = 0


class RecipeChanges(BaseModel):
    """What a bulk edit sets. Anything not sent is left alone."""

    model_config = ConfigDict(extra="forbid")

    style_id: int = 0
    style: str = ""
    available: bool = False


class RecipeBulkUpdate(BaseModel):
    ids: List[int] = Field(min_length=1)
    changes: RecipeChanges


class RecipeBulkDelete(BaseModel):
    ids: List[int] = Field(min_length=1)


# --- The menu ---------------------------------------------------------------

class StyleDraft(BaseModel):
    """A section of the menu. id 0 creates."""

    id: int = 0
    name: str
    #: Left out, a section takes its position in the list that was sent.
    sort_order: int = 0
    #: Which of the two sections the menu works out for itself, if this is one
    #: of them: "popular" or "unfiled". They have no row, so there is no id --
    #: the name and the position are kept as settings instead, and this says
    #: which pair. Blank is an ordinary section.
    dynamic: Literal["", "popular", "unfiled", "virgin", "handcrafted"] = ""
    #: Whether the menu draws it. A dynamic heading keeps this in its own
    #: setting rather than a column, the same way its name and rank are kept.
    shown: bool = True


class StyleDrafts(ArrayBody, RootModel[List[StyleDraft]]):
    """Every section at once: reordering one renumbers its neighbours.

    The two dynamic headings travel in the same list, because they are
    headings on the same menu and one drag past another renumbers both. That
    they are stored in different places -- a column for a row, a setting for a
    heading with no row -- is the endpoint's problem and not the screen's.
    """


class MenuPlacement(BaseModel):
    """Where one drink sits: which section, and in what order."""

    id: int
    #: 0 is unfiled.
    style_id: int = 0
    sort_order: int = 0


class MenuPlacements(ArrayBody, RootModel[List[MenuPlacement]]):
    """One drag moves a drink and renumbers whichever drinks it landed among."""


# --- Ingredients ------------------------------------------------------------

class IngredientDraft(BaseModel):
    """One catalogue row. Absent fields are left as they are.

    Except brand, desc, abv and character, which are written whether or not
    they were sent: a save that names an ingredient without a brand is saying
    it has none.
    """

    #: 0 creates.
    id: int = 0
    #: As stored, braces and all: "Lemon {Juice}".
    name: str = ""
    brand: str = ""
    desc: str = ""
    abv: int = 0
    #: What it tastes of. See model/ingredient.py.
    character: int = 0
    #: What kind of bottle it is. A garnish is forced external on save --
    #: nothing perches a lime wheel through a length of tubing.
    type: int = 0
    external: bool = False
    image_light: str = ""
    image_dark: str = ""
    #: What this sits under; 0 for none.
    parent_id: int = 0
    #: Preference order among siblings; lowest is reached for first.
    substitute_rank: int = 0
    #: Cleared for a bottle that should never stand in for its category.
    can_substitute: bool = True
    #: Kept off the shots list by hand. Written only when sent, like the
    #: prices below -- a screen that does not edit it must not clear it.
    exclude_from_shots: bool = False
    #: The bottle it is bought in. Written only when sent, unlike brand and
    #: abv above -- a screen that does not edit prices must not clear them.
    bottle_ml: float = 0
    bottle_cost: float = 0


class BottleLoad(BaseModel):
    """A fresh bottle on the machine, at whatever it cost this time.

    The whole of the cost model. Pours already made keep the price they were
    poured at, because each one wrote down what it cost at the time; this sets
    the price for everything poured from here on.
    """

    #: What the bottle holds. 0 leaves whatever was there.
    bottle_ml: float = 0
    #: What it cost. 0 leaves whatever was there -- to say a bottle costs
    #: nothing, there is nothing to track.
    bottle_cost: float = 0


class IngredientPlacement(BaseModel):
    """Where one ingredient sits in the tree. Structure only.

    Names and pictures go through the ordinary save; a field absent here is
    left as it was.
    """

    id: int
    parent_id: int = 0
    substitute_rank: int = 0
    can_substitute: bool = True


class IngredientPlacements(ArrayBody, RootModel[List[IngredientPlacement]]):
    """One drag in the tree moves a row and renumbers the siblings it landed among."""


class ComponentDraft(BaseModel):
    """One thing that goes into a mix, as a share rather than an amount."""

    component_id: int
    parts: float = 1
    share_group: int = 0
    share_mode: ShareMode = "and"


class ComponentDrafts(ArrayBody, RootModel[List[ComponentDraft]]):
    """What an ingredient is made of, replaced wholesale. Empty unmakes it."""


# --- Dispensers -------------------------------------------------------------

class DispenserLoad(BaseModel):
    """A bottle going on a pump.

    An ingredient on its own is a complete answer and the everyday one: that is
    what the dropdown beside each pump sends, and what a bar that tags nothing
    and counts nothing ever sends. The rest is the same act saying more.

    There is no price here. The rate is the catalogue's and nothing else's, so
    loading an unpriced ingredient gives an unpriced vessel -- which is the
    honest answer, and the one that keeps a guess out of a total.
    """

    #: What is going on it. 0 empties the pump.
    ingredient_id: int = 0
    #: A vessel that already exists, taken off the shelf and stood on this
    #: pump. What it holds comes with it, so `ingredient_id` is ignored -- the
    #: jug knows, and it is the thing being moved. 0 for the everyday case,
    #: which is a bottle nobody has tagged.
    container_id: int = 0
    #: How much it holds when full. Left out, the bottle stays unmeasured,
    #: which counts nothing and is what a machine with no sensors always did.
    #: The catalogue bottle used to fill this in, and a size with no fill reads
    #: as empty -- so the everyday click took the pump off the menu.
    #:
    #: Null says unmeasured outright, which is how a size is taken back off.
    capacity_ml: Optional[int] = None
    #: Whether it is going on full. A fill is what starts the count, so this is
    #: the difference between a pump that tracks its level and one that does
    #: not.
    fill: bool = False


# --- Options ----------------------------------------------------------------

#: Every option, each of them optional: a save writes the keys it was sent and
#: leaves the rest alone. Built from SystemOptions rather than written out
#: again, so a new option cannot be readable but unwritable. `extra="forbid"`
#: because a misspelled key used to be written to the options table as a row
#: nothing would ever read again.
OptionsPatch = create_model(
    "OptionsPatch",
    __config__=ConfigDict(extra="forbid"),
    # Each field keeps the type and the default it has as a response, so an
    # option cannot be readable as one thing and writable as another, and
    # nothing here is nullable. Which keys were actually sent is
    # model_fields_set's job, not a sentinel's.
    **{
        name: (field.annotation, field.default)
        for name, field in SystemOptions.model_fields.items()
    },
)
OptionsPatch.__doc__ = "Options to write. Anything not sent is left alone."


class OptionsSave(BaseModel):
    options: OptionsPatch
    #: Sign this browser out as part of the save, for when the change was the
    #: password it is logged in with.
    logout: bool = False


class UploadConfirm(BaseModel):
    """Put a database that already passed /ws/upload in place."""

    file_name: str


# --- Network ----------------------------------------------------------------

class NetworkConfig(BaseModel):
    """Run our own access point, or join an existing network.

    Applied on a worker thread, because the switch pulls the rug out from under
    whatever connection this request arrived on.
    """

    mode: Literal["ap", "client"] = "ap"
    #: The network to join. Required in client mode.
    ssid: str = ""
    #: Omitted keeps the stored password; the status endpoint never returns one,
    #: so a blank field in the UI cannot be told from a deliberate erasure.
    #: Sent blank *is* a deliberate erasure -- which is the difference between
    #: a key being absent and a key being empty, and why these read
    #: model_fields_set rather than looking for None.
    passwd: str = ""
    hidden: bool = False
    ap_ssid: str = ""
    ap_passwd: str = ""


class AdvisorBottle(BaseModel):
    id: int
    name: str
    size: float
    price: float
    pumpable: bool
    # Each inner list is one complete way of supplying this ingredient.
    alternatives: List[List[int]]
    blends: Dict[str, Dict[str, float]]
    review: List[int]


class AdvisorSlot(BaseModel):
    id: int
    bottle: int
    empty: bool
    remaining: Optional[float]
    daily: float


class AdvisorRecipe(BaseModel):
    id: int
    name: str
    photo: str
    featured: bool
    classic: bool
    rank: int
    pours: int
    requests: int
    # Desired pump ingredients and actual flows (including blends).
    choices: Dict[str, ProductChoice] = Field(default_factory=dict)
    needs: Dict[str, float]
    flows: Dict[str, float]
    manual: Dict[str, float]
    preparation: bool


class AdvisorData(BaseModel):
    bottles: List[AdvisorBottle]
    slots: List[AdvisorSlot]
    recipes: List[AdvisorRecipe]
    pantry: Dict[str, bool]


class PantryChange(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    stocked: Optional[bool] = None
