/**
 * The API contract, as TypeScript.
 *
 * Nothing here describes a shape. Every type below is an alias into
 * `schema.d.ts`, which is generated from `../ui/openapi.json`, which is
 * generated from the pydantic models the Flask endpoints take their bodies
 * through and serialise their answers through. One description of the API, in
 * `ui/bartendro/schema.py`, and this file cannot disagree with it.
 *
 * To change either half of the contract: edit the model, then
 *
 *     uv run scripts/gen-openapi.py && (cd frontend && npm run gen:api)
 *
 * CI runs `gen-openapi.py --check`, so a shape that changed without the spec
 * being regenerated fails the build rather than the browser.
 *
 * What remains hand-written is the handful of shapes that never cross the
 * wire, at the foot of the file.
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
/** Where the machine sends mail from. Never carries the password. */
export type EmailSettings = S["EmailSettings"];
export type EmailSave = S["EmailSave"];
export type NetworkApplyResult = S["NetworkApplyResult"];
export type WifiNetwork = S["WifiNetwork"];

export type PourReport = S["PourReport"];

/** One column of a chart: a slice of time and what went through it. */
export type Bucket = S["Bucket"];

/** Somebody, and what they got through. Never public. */
export type UserTally = S["UserTally"];

/** What may go on a screen the whole room can see. */
export type PublicDashboard = S["PublicDashboard"];
/** One line of the wall display's live feed: who, what, and when. */
export type RecentPour = S["RecentPour"];
export type Trending = S["Trending"];
export type DebugInfo = S["DebugInfo"];

/** A shape of glass the bar keeps, with a count of where they all are. */
export type GlassType = S["GlassType"];

/** Everything pourable on its own, and how big one is. */
export type ShotList = S["ShotList"];

/** One bottle a guest could have a shot of, straight. */
export type ShotOption = S["ShotOption"];

/** One clip the machine could be told to play. */
export type Sound = S["Sound"];

/** Who this browser is logged in as. */
export type Session = S["Session"];
export type Device = S["Device"];
export type Tag = S["Tag"];

/** What the machine is reading tags with, if anything. */
export type TagReader = S["TagReader"];
export type DeviceRole = Session["device"];
export type PairingOffer = S["PairingOffer"];

/** Someone the machine knows. Never carries a password. */
export type UserAccount = S["UserAccount"];

/** What someone may do. Guest is authenticated without being authorised. */
export type Role = Session["role"];

/** A guess at how drunk somebody is, carrying its own assumptions. */
export type BacEstimate = S["BacEstimate"];

/** The same, for somebody else, on the people page. */
export type UserBac = S["UserBac"];

/** What somebody may say about themselves, for the estimate. */
export type Sex = UserAccount["sex"];

/** A physical glass with an NFC tag in its base. */
export type Glass = S["Glass"];

/** A vessel with a tag on it, standing on a pump. */
export type Container = S["Container"];
export type ContainerDraft = S["ContainerDraft"];

/** What a swipe of a tag turned out to mean. */
export type ScanResult = S["ScanResult"];

/** unknown: nobody entered that tag. unclaimed: ask who this is. claimed: they are logged in. */
export type ScanStatus = ScanResult["status"];

/** What a guest may turn an unknown tag into. Not the same list as TagKind: a
 *  bottle is entered behind the bar, never offered at the welcome screen. */
export type ClaimableKind = ScanResult["kinds"][number];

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
 * What somebody may say about themselves, and what each answer is called.
 *
 * Three screens ask this and each wrote its own list. Two agreed; the people
 * page said "M", "F" and "--", which is not the same offer -- "--" reads as a
 * field nobody filled in, where the answer being offered is a person declining
 * to say. The estimate is built to take that answer, so it deserves words.
 *
 * The values come from the contract; only the labels are a choice, and there
 * is one of them now.
 */
export const SEXES: { value: Sex; label: string }[] = [
  { value: "male", label: "Male" },
  { value: "female", label: "Female" },
  { value: "", label: "Rather not" },
];

/**
 * What an ingredient tastes of, as the database numbers it.
 *
 * Read by the arithmetic that sizes a pour -- sweet and tart are the two the
 * sweetness and tartness adjustments move -- and by nothing else.
 *
 * "None" rather than "Unknown", because it is not ignorance: everybody knows
 * what Cointreau tastes like, and leaving this unset says the sweetness
 * control should not reach for that bottle. That is a decision, and the
 * ordinary one.
 *
 * Three numbers are missing on purpose. 1 meant Alcohol, which is not a
 * flavour and is now read off `abv` -- see `isAlcoholic`; 4 meant External
 * until that became a column of its own; 6 meant Garnish until that became a
 * kind of bottle. Reusing any of them would make a database stepped back a
 * version read something as what it is not.
 */
export const INGREDIENT_CHARACTERS: Record<number, string> = {
  0: "None",
  2: "Tart",
  3: "Sweet",
  5: "Bitter",
};

/**
 * What kind of bottle an ingredient is: the shelf's answer rather than the
 * palate's.
 *
 * A separate question from the one above, because it always was. Campari
 * tastes bitter and is a perfectly good shot; two dashes of Angostura is a
 * seasoning. The shots list used to tell them apart by matching the word
 * "bitters" in a name, which is what this replaces.
 */
export const TYPE_GARNISH = 4;

export const INGREDIENT_TYPES: Record<number, string> = {
  0: "Unknown",
  1: "Alcohol",
  2: "Mixer",
  3: "Bitters",
  4: "Garnish",
};

// --- Requests, generated --------------------------------------------------
//
// What each endpoint accepts. These are shaped the opposite way round from the
// responses above: a field with a default is optional here, because the caller
// may leave it out, where a response always carries every field.
//
// `Required<...>` is how a screen says it holds a complete one. The recipe
// editor always has a name, a list of steps and a list of lines, even when
// they are empty -- what is optional is what may be left out of the *request*,
// not what the editor is allowed to be missing.

/** A glass being entered or corrected. */
export type GlassDraft = S["GlassDraft"];

/** Who is picking a glass up. */
export type GlassClaim = S["GlassClaim"];

/** Who you say you are, and what proves it. */
export type Credentials = S["Credentials"];
export type FirstAdmin = S["FirstAdmin"];
export type PairingWanted = S["PairingWanted"];

/** A person being added or changed. An absent field is left as it was. */
export type UserDraft = S["UserDraft"];

/**
 * What somebody may change about their own account.
 *
 * Deliberately smaller than UserDraft: no name and no role. Those are what
 * they log in with and what they are allowed to do, and neither is a thing to
 * let an account holder set on their own behalf.
 */
export type ProfileUpdate = S["ProfileUpdate"];

/** Drinks poured, newest first. */
export type PourHistory = S["PourHistory"];

/** One act of the machine pouring, as a person reads it back. */
export type PourEntry = S["PourEntry"];

/** How much of what to put in the glass. */
export type PourRequest = S["PourRequest"];

/** A recipe as the save endpoint accepts it. Only the name is required. */
export type RecipeDraft = S["RecipeDraft"];

/** One recipe line as it is sent. */
export type DraftIngredient = S["DraftIngredient"];

/** One instruction as it is sent. */
export type DraftStep = S["DraftStep"];

/**
 * A recipe with every field settled: what the editor holds while you type.
 *
 * `style` is left out rather than filled in. Naming a section in words is for
 * importing a recipe from somewhere that has no ids; the editor picks one from
 * the menu it already loaded, so it always has an id to send.
 */
export type RecipeDraftState = Required<Omit<RecipeDraft, "style" | "steps" | "ingredients">> & {
  steps: DraftStepState[];
  ingredients: DraftIngredientState[];
};

/** One line of the recipe being edited, every field settled. */
export type DraftIngredientState = Required<DraftIngredient>;

/** One instruction being edited, every field settled. */
export type DraftStepState = Required<DraftStep>;

/** A catalogue row being saved. An absent field is left as it was. */
export type IngredientDraft = S["IngredientDraft"];

/** Where one ingredient sits in the tree. Structure only. */
export type IngredientPlacement = S["IngredientPlacement"];

/** What an ingredient is made of, as one share of a mix. */
export type ComponentDraft = S["ComponentDraft"];

/** A bottle going on a pump. An ingredient alone is a complete answer. */
export type DispenserLoad = S["DispenserLoad"];

/** A section of the menu being created, renamed or reordered. id 0 creates. */
export type StyleDraft = S["StyleDraft"];

/** Where one drink sits on the menu. */
export type MenuPlacement = S["MenuPlacement"];

/** What a bulk edit sets across many recipes. */
export type RecipeChanges = S["RecipeChanges"];

/** Options to write. Anything left out keeps the value the machine has. */
export type OptionsPatch = S["OptionsPatch"];

/** Run our own access point, or join an existing network. */
export type NetworkConfig = S["NetworkConfig"];

// --- UI-only shapes --------------------------------------------------------
//
// What is left: shapes that exist on this side of the wire and nowhere else.

/** A named amount offered on the pour screen. */
export interface PourVolume {
  name: string;
  ml: number;
}
