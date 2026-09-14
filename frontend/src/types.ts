/**
 * The API contract, as TypeScript.
 *
 * The response shapes are not written here any more -- they are aliases into
 * `schema.d.ts`, which is generated from `../ui/openapi.json`, which is
 * generated from the pydantic models the Flask endpoints serialise through.
 * One description of the API, in `ui/bartendro/schema.py`, and this file
 * cannot disagree with it.
 *
 * To change a response: edit the model, then
 *
 *     uv run scripts/gen-openapi.py && (cd frontend && npm run gen:api)
 *
 * CI runs `gen-openapi.py --check`, so a response that changed without the
 * spec being regenerated fails the build rather than the browser.
 *
 * What is still hand-written below is everything the server does not yet
 * model: request bodies, and the few shapes that only exist in the UI.
 */

import type { components } from "./schema";

type S = components["schemas"];

// --- Responses, generated -------------------------------------------------

export type DrinkIngredient = S["DrinkIngredient"];
export type DrinkStep = S["DrinkStep"];
export type Drink = S["Drink"];
export type DrinkStyle = S["DrinkStyle"];

export type Ingredient = S["Ingredient"];
export type IngredientComponent = S["IngredientComponent"];

export type DispenserInfo = S["DispenserInfo"];
export type DispenserTicks = S["DispenserTicks"];

export type SystemOptions = S["SystemOptions"];
export type DisplayOptions = S["DisplayOptions"];

export type LiquidLevel = S["LiquidLevel"];
export type LiquidLevelState = S["LiquidLevelState"];

export type NetworkStatus = S["NetworkStatus"];
export type NetworkApplyResult = S["NetworkApplyResult"];
export type WifiNetwork = S["WifiNetwork"];

export type PourReport = S["PourReport"];
export type Trending = S["Trending"];
export type DebugInfo = S["DebugInfo"];

/** Whether the machine can pour right now, and why not if it cannot. */
export type HardwareStatus = S["Status"];

/**
 * An action that can fail without it being an HTTP error.
 *
 * A pump that will not answer a ping is a fact about the hardware, not a bad
 * request, so it comes back as `{ok: false, message}` at 200.
 */
export type Outcome = S["Outcome"];

// --- Values taken from the contract ---------------------------------------
//
// Derived rather than restated: adding a unit or a character to the Python
// model and regenerating makes every switch over these fail to compile until
// the new case is handled.

/** The five ways a recipe amount can be written down. */
export type UnitName = DrinkIngredient["unit"];

/** What an ingredient contributes to a drink. */
export type CharacterName = DrinkIngredient["character"];

/** Who delivers an ingredient: the pump, a person by design, or nobody. */
export type PourRole = DrinkIngredient["role"];

/** How the rows of a group relate to each other. */
export type ShareMode = IngredientComponent["share_mode"];

/** Whether the machine runs its own access point or joins an existing network. */
export type WifiMode = NetworkStatus["configured_mode"];

export const UNIT_NAMES: UnitName[] = ["parts", "oz", "ml", "dash", "pcs"];

/** Units the pump cannot meter, whatever is plumbed. */
export const NON_DISPENSABLE_UNITS: UnitName[] = ["dash", "pcs"];

/**
 * What an ingredient contributes to a drink, as the database numbers it.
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

// --- Requests and UI-only shapes, hand-written ----------------------------
//
// The server does not model request bodies yet, so these are still a
// transcription. They are the next thing to generate.

/** A named amount offered on the pour screen. */
export interface PourVolume {
  name: string;
  ml: number;
}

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

export interface NetworkConfig {
  mode: WifiMode;
  ssid?: string;
  /** Omit to keep the stored password; the server never returns it. */
  passwd?: string;
  hidden?: boolean;
  ap_ssid?: string;
  ap_passwd?: string;
}
