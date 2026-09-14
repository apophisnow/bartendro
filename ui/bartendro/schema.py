# -*- coding: utf-8 -*-
"""
The shapes the API answers with.

These are the contract. Endpoints serialise through them, the OpenAPI spec is
generated from them, and frontend/src/types.ts is generated from that -- so
there is one description of the API and TypeScript cannot disagree with Flask.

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
403 for logged out, 503 for busy, 500 for broken.
"""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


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


class Session(BaseModel):
    """Whether this browser is logged in."""

    authenticated: bool
    user: str = ""


class Restarting(BaseModel):
    restarting: Literal[True] = True


# --- Dispensers -------------------------------------------------------------

class DispenserInfo(BaseModel):
    id: int
    ingredient_id: int = 0
    ingredient_name: str = ""
    level_reading: int = 0
    #: 0 = out, 1 = ok, 2 = low.
    level_state: int = 0
    #: "#rrggbb" for this pump's own light; blank leaves the stock animations.
    led_color: str = ""
    #: Whether a pump answers at this place in the chain. A bottle assigned to
    #: a position with no pump behind it cannot be poured.
    connected: bool = True


class DispenserTicks(BaseModel):
    """Raw hall-sensor counts, for working out why a pump will not stop."""

    dispenser: int
    ticks: int
    dispensing: int
    over_current: int


class LedsApplied(BaseModel):
    lit: int


class ColoursAssigned(BaseModel):
    assigned: int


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
    login_name: str = "bartendro"
    login_passwd: str = ""
    metric: bool = False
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
    use_shotbot_ui: bool = False
    show_feeling_lucky: bool = False
    turbo_mode: bool = False
    #: Everyday ceiling on any one ingredient in a drink. Batch pours bypass it.
    max_ingredient_ml: int = 120
    wifi_mode: str = "ap"
    wifi_ssid: str = ""
    wifi_passwd: str = ""
    wifi_hidden: bool = False
    ap_ssid: str = "bartendro"
    ap_passwd: str = ""


class OptionsResponse(BaseModel):
    options: SystemOptions


class OptionsSaved(BaseModel):
    reload: bool = False


class DisplayOptions(BaseModel):
    """What the drinks screen is allowed to know.

    An allowlist, not a filtered copy of the options table: that table holds
    the admin password, and an option added later must not leak simply because
    nobody remembered to exclude it.
    """

    metric: bool = False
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
    use_shotbot_ui: bool = False
    must_login_to_dispense: bool = False
    max_ingredient_ml: int = 120
    #: Not an option: the absolute failsafe nothing may exceed, batch included.
    max_dispense_ml: int


class UploadAccepted(BaseModel):
    """A database that parsed. Nothing has been replaced yet."""

    file_name: str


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


class DayTally(BaseModel):
    date: str
    count: int = 0
    volume_ml: int = 0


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
    by_day: List[DayTally] = Field(default_factory=list)


class TrendingDrink(BaseModel):
    drink_id: int
    name: str
    count: int = 0


class Trending(BaseModel):
    """What is being poured lately. Public, so the kiosk can ask."""

    begin: int
    end: int
    drinks: List[TrendingDrink] = Field(default_factory=list)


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
    #: What it contributes to a drink. See model/ingredient.py.
    character: int = 0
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
    #: What it is made from, when it is made rather than poured.
    components: List[IngredientComponent] = Field(default_factory=list)


class SavedId(BaseModel):
    """The row that was written, whether it was new or not."""

    id: int


class BulkSaved(BaseModel):
    saved: int


class ImageSaved(BaseModel):
    """Where the picture ended up, ready to put in an <img src>."""

    url: str


# --- Drinks -----------------------------------------------------------------

class IngredientRef(BaseModel):
    """An ingredient named in passing: what was poured, or what it was made of."""

    ingredient_id: int
    name: str = ""
    short_name: str = ""


class MadeFrom(IngredientRef):
    """One part of a mix built in the glass, with its share of the line."""

    ml: float = 0
    led_color: str = ""


class DrinkStep(BaseModel):
    """One instruction in a recipe's method."""

    id: int
    seq: int = 0
    text: str = ""


class DrinkIngredient(BaseModel):
    """One line of a recipe: an ingredient, how much, and who delivers it."""

    ingredient_id: int
    name: str = ""
    short_name: str = ""
    #: What the machine will actually pour, when it differs from the recipe.
    poured_as: Optional[IngredientRef] = None
    #: What it is being made from, when nothing on the shelf is it. Separate
    #: from poured_as: standing in for something and being built out of several
    #: things are different facts about a drink.
    made_from: Optional[List[MadeFrom]] = None
    #: The colour of the pump that will turn for this, or blank.
    led_color: str = ""
    abv: float = 0
    #: What it contributes to the drink; not whether anyone pumps it.
    character: Literal["alcohol", "sweet", "tart", "bitter", "garnish", "unknown"] = "unknown"
    #: Nobody pumps this one, whatever the recipe says.
    external: bool = False
    value: float = 0
    unit: Literal["parts", "ml", "oz", "dash", "pcs"] = "parts"
    #: Ready to read, e.g. "2 dashes".
    amount: str = ""
    #: Null for parts before a size is chosen, and for garnishes.
    ml: Optional[float] = None
    #: Who delivers this: the pump, a person by design, or nobody.
    role: Literal["machine", "hand", "missing"] = "missing"
    dispensed: bool = False
    #: True for both "hand" and "missing". Superseded by role.
    manual: bool = True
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
    #: Position within the section.
    sort_order: int = 0
    #: Can it be poured right now, given what is loaded.
    available: bool = False
    #: Is it on the menu at all -- an editorial choice, not a hardware fact.
    on_menu: bool = False
    #: Names of the ingredients that make it unpourable.
    unavailable_because: List[str] = Field(default_factory=list)
    sugg_size: int = 0
    pour_count: int = 0
    image_light: str = ""
    image_dark: str = ""
    ingredients: List[DrinkIngredient] = Field(default_factory=list)
    steps: List[DrinkStep] = Field(default_factory=list)


class DrinkStyle(BaseModel):
    """A section of the menu, with how many drinks are filed under it."""

    id: int
    name: str = ""
    sort_order: int = 0
    drinks: int = 0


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
