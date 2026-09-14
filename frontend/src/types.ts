/** One line of a recipe: an ingredient plus how much of it. */
export interface DrinkIngredient {
  ingredient_id: number;
  name: string;
  /** The same name with its optional words dropped, for a label with no room. */
  short_name: string;
  /** What the machine will actually pour, when it differs from what the recipe asks for. */
  poured_as: { ingredient_id: number; name: string; short_name: string } | null;
  /** What it is being made from, when nothing on the shelf is it. */
  made_from:
    | { ingredient_id: number; name: string; short_name: string; ml: number; led_color: string }[]
    | null;
  /** The colour of the pump that will turn for this, or blank. */
  led_color: string;
  abv: number;
  /** What it contributes to the drink; not whether anyone pumps it. */
  character: "alcohol" | "sweet" | "tart" | "bitter" | "garnish" | "unknown";
  /** Nobody pumps this one, whatever the recipe says. */
  external: boolean;
  value: number;
  unit: "parts" | "ml" | "oz" | "dash" | "pcs";
  /** Ready to read, e.g. "2 dashes". */
  amount: string;
  /** Null for parts before a size is chosen, and for garnishes. */
  ml: number | null;
  /** Who delivers this: the pump, a person by design, or nobody. */
  role: "machine" | "hand" | "missing";
  dispensed: boolean;
  /** @deprecated true for both "hand" and "missing"; use role */
  manual: boolean;
  step_id: number | null;
  /** @deprecated use value and unit */
  parts: number;
}

/** One instruction in a recipe's method. */
export interface DrinkStep {
  id: number;
  seq: number;
  text: string;
}

export interface Drink {
  id: number;
  name: string;
  desc: string;
  style: string;
  /** Can it be poured right now, given what is loaded. */
  available: boolean;
  /** Is it on the menu at all -- an editorial choice, not a hardware fact. */
  on_menu: boolean;
  /** Names of the ingredients that make it unpourable. */
  unavailable_because: string[];
  sugg_size: number;
  /** The menu section's name, its id, and where the section sits. */
  style_id: number;
  style_rank: number;
  /** Position within the section. */
  sort_order: number;
  pour_count: number;
  image_light: string;
  image_dark: string;
  ingredients: DrinkIngredient[];
  steps: DrinkStep[];
}

export interface PourVolume {
  name: string;
  ml: number;
}

/** A row in the ingredient catalogue -- anything that can go in a drink. */
export interface Ingredient {
  id: number;
  /** Ready to show: "Lemon Juice". Never carries braces. */
  name: string;
  /** The same name with its optional words dropped: "Lemon". */
  short_name: string;
  /**
   * As stored, braces and all: "Lemon {Juice}".
   *
   * Only the editor wants this. Everything else takes name or short_name,
   * which the machine has already worked out.
   */
  name_pattern: string;
  brand: string;
  desc: string;
  abv: number;
  /** What it contributes to a drink. See INGREDIENT_CHARACTERS. */
  character: number;
  /** Nobody pumps this one: an egg white, or a bottle that is on the bar but
   * not plumbed in. Its character still counts towards the drink's balance. */
  external: boolean;
  image_light: string;
  image_dark: string;
  /** What this sits under; 0 for none. Any ingredient may hold others. */
  parent_id: number;
  /** Preference order among siblings; lowest is reached for first. */
  substitute_rank: number;
  /** Cleared for a bottle that should never stand in for its category. */
  can_substitute: boolean;
  /**
   * What this is made from, when it is made rather than poured.
   *
   * An ingredient with components is a mix: sweet and sour is two parts syrup
   * to two parts citrus, and a bar holding those can make it in the glass.
   */
  components: IngredientComponent[];
}

/**
 * How the rows of a group relate to each other.
 *
 * "and" needs every one of them. "or" takes the first that is loaded and
 * treats the rest as fallbacks. "and_or" divides the share between whichever
 * are loaded, so a missing one leaves its part to the others.
 */
export type ShareMode = "and" | "or" | "and_or";

/** One thing that goes into a mix, as a share rather than an amount. */
export interface IngredientComponent {
  component_id: number;
  /** Parts of the whole mix, grouped or not. */
  parts: number;
  /** Rows sharing a group are related; share_mode says how. Zero stands alone. */
  share_group: number;
  share_mode: ShareMode;
  sequence: number;
}

export interface DispenserInfo {
  id: number;
  ingredient_id: number;
  ingredient_name: string;
  level_reading: number;
  level_state: number; // 0=Out, 1=OK, 2=Low
  /** "#rrggbb" for this pump's own light; blank leaves the stock animations. */
  led_color: string;
  /** Whether a pump answers at this place in the chain. */
  connected: boolean;
}

export interface SystemOptions {
  /** Run with no router board attached, pretending every pour worked. */
  simulate_hardware: boolean;
  login_name: string;
  login_passwd: string;
  must_login_to_dispense: boolean;
  metric: boolean;
  drink_size: number;
  shot_size: number;
  standard_pour_ml: number;
  taster_size: number;
  test_dispense_ml: number;
  show_strength: boolean;
  /** The plain Double switch, twice the standard pour of the base spirit. */
  show_double: boolean;
  show_size: boolean;
  show_taster: boolean;
  strength_steps: number;
  turbo_mode: boolean;
  use_liquid_level_sensors: boolean;
  use_shotbot_ui: boolean;
  show_feeling_lucky: boolean;
  /** Everyday ceiling on any one ingredient in a single drink. */
  max_ingredient_ml: number;
  [key: string]: unknown;
}

/** The five ways a recipe amount can be written down. */
export type UnitName = "parts" | "ml" | "oz" | "dash" | "pcs";

export const UNIT_NAMES: UnitName[] = ["parts", "oz", "ml", "dash", "pcs"];

/** Units the pump cannot meter, whatever is plumbed. */
export const NON_DISPENSABLE_UNITS: UnitName[] = ["dash", "pcs"];

/**
 * What an ingredient contributes to a drink.
 *
 * 4 is missing on purpose: it meant External until that became a column of its
 * own, and reusing it would make a database stepped back a version read every
 * bitter as something nobody pumps.
 */
export const CHARACTER_GARNISH = 6;

export const INGREDIENT_CHARACTERS: Record<number, string> = {
  0: "Unknown",
  1: "Alcohol",
  2: "Tart",
  3: "Sweet",
  5: "Bitter",
  6: "Garnish",
};

/** One ingredient line while a recipe is being edited. */
export interface DraftIngredient {
  ingredient_id: number;
  value: number;
  unit: UnitName;
  /** Index into the draft's steps, or null for the implicit dispensing step. */
  step: number | null;
  manual: boolean;
}

/** A recipe in the shape the save endpoint accepts. */
export interface RecipeDraft {
  id: number;
  name: string;
  desc: string;
  /** The menu section, by id. 0 for unfiled. */
  style_id: number;
  sugg_size: number;
  available: boolean;
  image_light: string;
  image_dark: string;
  steps: { text: string }[];
  ingredients: DraftIngredient[];
}

/** Whether the machine can pour right now, and why not if it cannot. */
export interface HardwareStatus {
  /** Simulation was set in the environment, so the setting cannot turn it off. */
  simulate_forced?: boolean;
  state: "starting" | "checking" | "ready" | "low" | "out" | "pouring" | "error";
  ok: boolean;
  busy: boolean;
  message: string;
  dispensers: number;
  software_only: boolean;
}

/** A substitution class: an abstract ingredient and the products satisfying it. */

/** Whether the machine runs its own access point or joins an existing network. */
export type WifiMode = "ap" | "client";

export interface WifiNetwork {
  ssid: string;
  /** 0-100, as reported by NetworkManager. */
  signal: number;
  secure: boolean;
}

/** Outcome of the last mode switch, polled after the connection comes back. */
export interface NetworkApplyResult {
  busy: boolean;
  phase: "idle" | "applying" | "ok" | "failed";
  error: string;
  target: string;
  finished_at: number;
}

export interface NetworkStatus {
  /** False when there is no wifi radio, or no NetworkManager to drive it. */
  available: boolean;
  reason: string;
  mode: WifiMode | "unknown";
  ssid: string;
  ip: string;
  connected: boolean;
  device: string;
  /** What the operator asked for, which may differ from what is live. */
  configured_mode: WifiMode;
  configured_ssid: string;
  hidden: boolean;
  ap_ssid: string;
  /** Passwords are never sent back; these only say whether one is set. */
  ap_secured: boolean;
  wifi_passwd_set: boolean;
  ap_ip: string;
  last_result: NetworkApplyResult;
}

export interface NetworkConfig {
  mode: WifiMode;
  ssid?: string;
  /** Omit to keep the stored password; the server never returns it. */
  passwd?: string;
  hidden?: boolean;
  ap_ssid?: string;
  ap_passwd?: string;
}

/** One dispenser's liquid-level calibration. Null means the sensor didn't answer. */
export interface LiquidLevel {
  id: number;
  low: number | null;
  out: number | null;
  current: number | null;
}

export interface LiquidLevelState {
  dispensers: LiquidLevel[];
  /** Mirrors the use_liquid_level_sensors option. */
  enabled: boolean;
}

/**
 * Presentation settings for the customer-facing screen.
 *
 * A public subset of the options table -- the kiosk is not logged in, so it
 * cannot read /ws/options, and must never see the credentials held there.
 */
export interface DisplayOptions {
  metric: boolean;
  drink_size: number;
  taster_size: number;
  shot_size: number;
  /** One spirit measure inside a mixed drink. */
  standard_pour_ml: number;
  show_strength: boolean;
  show_double: boolean;
  show_size: boolean;
  show_taster: boolean;
  show_feeling_lucky: boolean;
  strength_steps: number;
  use_shotbot_ui: boolean;
  must_login_to_dispense: boolean;
  /** Everyday ceiling on any one ingredient in a single drink. */
  max_ingredient_ml: number;
  /** Absolute failsafe; nothing may exceed it, batch pours included. */
  max_dispense_ml: number;
}

/** A tally of what was poured, over some period. */
export interface PourReport {
  /** Seconds since the epoch, so a caller converts in its own timezone. */
  begin: number;
  end: number;
  drinks: { count: number; volume_ml: number };
  /** Counted apart from drinks: a night's service is not fifteen test shots. */
  shots: { count: number; volume_ml: number };
  top_drinks: { drink_id: number; name: string; count: number; volume_ml: number }[];
  top_ingredients: { ingredient_id: number; name: string; count: number; volume_ml: number }[];
  by_day: { date: string; count: number; volume_ml: number }[];
}

/** What is being poured lately. Public, so the kiosk can ask. */
export interface Trending {
  begin: number;
  end: number;
  drinks: { drink_id: number; name: string; count: number }[];
}

/** The machine's own account of itself, for when it is misbehaving. */
export interface DebugInfo {
  version: string;
  state: string;
  startup_error: string;
  software_only: boolean;
  dispensers: number;
  startup_log: string;
  log: string;
  log_path: string;
  counts: { drinks_poured?: number; shots_poured?: number };
  system: {
    hostname?: string;
    python?: string;
    platform?: string;
    uptime_seconds?: number;
    load?: number[];
    disk_free_mb?: number;
  };
}

/** A section of the menu, with how many drinks are filed under it. */
export interface DrinkStyle {
  id: number;
  name: string;
  sort_order: number;
  drinks: number;
}
