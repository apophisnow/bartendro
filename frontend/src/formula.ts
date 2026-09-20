import type { DrinkIngredient, PourVolume, UnitName } from "./types";
import { ML_PER_OZ, formatVolume } from "./lib/units";

// The conversions live in lib/units, with the formatting that goes with them.
// Re-exported here because this module is where half the app already reaches
// for arithmetic about drinks.
export { ML_PER_OZ, mlToOz, ozToMl } from "./lib/units";

const WARNING_ML = 8 * ML_PER_OZ; // 8oz warning threshold

export interface PourOptions {
  sizeScale?: number;
  totalMl?: number;
  isDouble?: boolean;
  sweetnessAdj?: number;
  tartnessAdj?: number;
}

/**
 * Calculate pour volumes for a drink recipe.
 *
 * ingredients: array from API with { name, parts, abv, type }
 * suggSize: total drink volume in ml for the standard recipe
 * sizeScale: multiplier for the whole drink (1.0 = standard, 0.5 = half, etc.)
 * isDouble: if true, doubles only the alcohol ingredients
 * sweetnessAdj: ml to add/subtract from sweet ingredients
 * tartnessAdj: ml to add/subtract from tart ingredients
 *
 * Returns array of { name, ml } with final pour volumes.
 */
export function calculatePourVolumes(
  ingredients: DrinkIngredient[],
  suggSize: number,
  {
    sizeScale = 1.0,
    totalMl,
    isDouble = false,
    sweetnessAdj = 0,
    tartnessAdj = 0,
  }: PourOptions = {}
): PourVolume[] {
  const totalParts = ingredients.reduce((sum, ing) => sum + ing.parts, 0);
  if (totalParts === 0) return [];

  const baseMl = totalMl ?? suggSize * sizeScale;

  return ingredients.map((ing) => {
    let ml = baseMl * (ing.parts / totalParts);

    if (isDouble && isAlcoholic(ing)) {
      ml *= 2;
    }

    if (ing.character === "sweet") {
      ml += sweetnessAdj;
    } else if (ing.character === "tart") {
      ml += tartnessAdj;
    }

    ml = Math.round(Math.max(0, ml) * 10) / 10;

    return { name: ing.name, ml };
  });
}

export function totalVolumeMl(pourVolumes: PourVolume[]): number {
  return pourVolumes.reduce((sum, v) => sum + v.ml, 0);
}

export function isOverWarningThreshold(pourVolumes: PourVolume[]): boolean {
  return totalVolumeMl(pourVolumes) > WARNING_ML;
}

export { WARNING_ML };

// --- Recipe strength -------------------------------------------------------
//
// The pour ceiling is expressed in pure ethanol, so the recipe editor needs to
// show the same number the ceiling is measured against. A dash is recorded at
// its nominal volume purely so its alcohol is counted -- it is never pumped.

export const REFERENCE_ABV = 0.4; // 80 proof, the unit the ceiling is quoted in
export const STD_DRINK_ML = 17.7; // ethanol in one US standard drink
export const ML_PER_DASH = 0.92;

/** Absolute volume for an amount, or null when the unit is relative. */
export function unitToMl(value: number, unit: UnitName): number | null {
  switch (unit) {
    case "ml":
      return value;
    case "oz":
      return value * ML_PER_OZ;
    case "dash":
      return value * ML_PER_DASH;
    default:
      return null; // parts are relative; a piece has no volume
  }
}

export interface RecipeStrength {
  totalMl: number;
  ethanolMl: number;
  standardDrinks: number;
  /** Ethanol as a fraction of liquid volume, which sets the drink's max size. */
  effectiveAbv: number;
}

/**
 * Total volume and alcohol for a draft recipe.
 *
 * Absolute amounts answer for themselves. Parts split whatever volume is left
 * over from `suggSize` after the absolute amounts are accounted for, which is
 * how a recipe can mix "2 oz whiskey" with "1 part syrup".
 */
export function recipeStrength(
  lines: { ingredient_id: number; value: number; unit: UnitName }[],
  suggSize: number,
  abvById: Map<number, number>
): RecipeStrength {
  let absoluteMl = 0;
  let totalParts = 0;
  for (const line of lines) {
    const ml = unitToMl(line.value, line.unit);
    if (ml !== null) absoluteMl += ml;
    else if (line.unit === "parts") totalParts += line.value;
  }

  const partsBudget = Math.max(0, suggSize - absoluteMl);

  let totalMl = 0;
  let ethanolMl = 0;
  for (const line of lines) {
    let ml = unitToMl(line.value, line.unit);
    if (ml === null) {
      if (line.unit !== "parts" || totalParts === 0) continue; // a garnish
      ml = partsBudget * (line.value / totalParts);
    }
    totalMl += ml;
    ethanolMl += ml * ((abvById.get(line.ingredient_id) ?? 0) / 100);
  }

  return {
    totalMl,
    ethanolMl,
    standardDrinks: ethanolMl / STD_DRINK_ML,
    effectiveAbv: totalMl > 0 ? ethanolMl / totalMl : 0,
  };
}

// --- Planning an actual pour ----------------------------------------------

export interface PlannedPour {
  /** Only what the machine will pump, keyed for the pour endpoint. */
  pours: {
    /** The loaded product being poured -- what the endpoint needs. */
    ingredient_id: number;
    name: string;
    /** What the recipe itself calls for, which may be a category. */
    askedFor: string;
    ml: number;
  }[];
  /** What a person adds by design, with a measurable amount for this pour. */
  byHand: (DrinkIngredient & { scaledMl: number })[];
  /** What nobody can deliver -- these are why a drink cannot be made. */
  missing: DrinkIngredient[];
  /** Total liquid in the glass, pumped and hand-added together. */
  totalMl: number;
  ethanolMl: number;
}

/**
 * Work out what to pour for a drink at a chosen size.
 *
 * The server has already resolved each line to an absolute volume at the
 * recipe's serving size, so scaling is proportional across the whole recipe --
 * a bigger drink is the same drink, not a differently balanced one. Only lines
 * the machine can actually deliver end up in `pours`; the rest are handed back
 * for the person to add, which is the difference between a drink that pours
 * and one that fails at the pump.
 */
/** Below this an alcoholic amount is a seasoning, not what the drink is built on. */
export const MIN_BASE_ML = 15;

/**
 * How close to the largest spirit another has to be to count as a base too.
 *
 * A Negroni is equal parts gin, Campari and vermouth -- three bases, not one
 * with two modifiers. A Cosmopolitan's Cointreau is a little over half the
 * vodka and is plainly not what the drink is built on. 0.8 puts the line
 * between those two readings.
 */
export const BASE_SHARE = 0.8;

/**
 * Whether there is alcohol in this, which is a fact about the bottle.
 *
 * Read off `abv` rather than off what the line tastes of. Alcohol used to be
 * one of the flavours, which made every bottle carrying it choose: Cointreau
 * marked Alcohol was a spirit no sweetness control could reach, and marked
 * Sweet it was a bottle the machine believed had no alcohol in it. Twenty-five
 * bottles on the bar this was written for were in the second state, the
 * vermouths and Campari among them.
 *
 * A number cannot be in two minds, and this is the same number the
 * blood-alcohol estimate has always read, so the two now agree about what is
 * alcoholic.
 */
export function isAlcoholic(line: { abv?: number }): boolean {
  return (line.abv ?? 0) > 0;
}

/**
 * The spirits a drink is built on.
 *
 * Usually one, but equal-parts drinks genuinely have several, and treating
 * only the largest as the base would make a Negroni's gin a double while its
 * Campari stayed put -- a different drink rather than a stronger one.
 *
 * Deliberately blind to anything small: a dash of absinthe or a bitters rinse
 * is a seasoning, and promoting a rinse to a base would be a rude surprise.
 * That threshold is what keeps the honest reading of "alcoholic" above from
 * dragging in two dashes of Angostura, which is 45% and a seasoning.
 */
export function baseSpirits(ingredients: DrinkIngredient[]): DrinkIngredient[] {
  const spirits = ingredients.filter((i) => isAlcoholic(i) && (i.ml ?? 0) >= MIN_BASE_ML);
  if (spirits.length === 0) return [];
  const largest = Math.max(...spirits.map((i) => i.ml ?? 0));
  return spirits.filter((i) => (i.ml ?? 0) >= largest * BASE_SHARE);
}

/**
 * The strength choices offered either side of normal.
 *
 * Double is the ceiling -- twice the base spirit is already a strong drink and
 * the pumps have a ceiling of their own -- and half is the floor, which is
 * about as weak as a drink can go before it stops being the same drink. The
 * middle positions are spaced evenly between.
 */
export function strengthLadder(steps: number): { label: string; multiplier: number }[] {
  const n = Math.max(1, Math.min(5, Math.round(steps)));
  const rungs: { label: string; multiplier: number }[] = [];

  for (let i = -n; i <= n; i++) {
    // Down to half below normal, up to double above it.
    const multiplier = i >= 0 ? 1 + i / n : 1 - (0.5 * -i) / n;
    let label: string;
    if (i === 0) label = "Normal";
    else if (i === n) label = "Double";
    else if (i === -n) label = "Half";
    else label = `${multiplier.toFixed(2).replace(/\.?0+$/, "")}\u00d7`;
    rungs.push({ label, multiplier: Math.round(multiplier * 100) / 100 });
  }
  return rungs;
}

export function planPour(
  ingredients: DrinkIngredient[],
  {
    targetMl,
    strength = 1,
    standardPourMl = 0,
  }: {
    targetMl?: number;
    /** Multiplier on the base spirit: 1 is the recipe, 2 is a double. */
    strength?: number;
    standardPourMl?: number;
  } = {}
): PlannedPour {
  const naturalMl = ingredients.reduce((sum, i) => sum + (i.ml ?? 0), 0);
  const scale = targetMl && naturalMl > 0 ? targetMl / naturalMl : 1;

  /*
   * The standard pour is a strength control, not a size one: it sets how much
   * of the base spirit goes in while the mixers keep whatever the recipe says.
   * Raise it and the same recipe comes out stronger; lower it and it comes out
   * longer. A recipe already built on the standard pour is left alone, which
   * is why there is no neutral value to configure -- matching is the neutral.
   *
   * It rides on the size scale so choosing a larger drink still scales
   * everything, strength included, rather than a big glass of mostly mixer.
   */
  // Worked out whether or not a standard pour is set, because Double needs it
  // either way: doubling is about the spirits a drink is built on, not about
  // every bottle in the glass.
  const bases = baseSpirits(ingredients);
  const isBase = (line: DrinkIngredient) => bases.includes(line);

  /*
   * The standard pour only moves a drink with one clear base. Where several
   * spirits share the billing -- a Negroni's equal thirds, a Long Island's
   * five -- the recipe author has already decided how they balance, and
   * setting each of them to a full measure would turn a Long Island into
   * seven ounces of liquor. Those keep their written amounts; Double still
   * doubles every base.
   */
  const clampBase = standardPourMl > 0 && bases.length === 1;

  const pours: PlannedPour["pours"] = [];
  const byHand: PlannedPour["byHand"] = [];
  const missing: DrinkIngredient[] = [];
  let totalMl = 0;
  let ethanolMl = 0;

  for (const line of ingredients) {
    // Strength moves the base spirit and nothing else. Scaling every alcoholic
    // line would turn a Cosmopolitan's Cointreau into a second double and make
    // a different drink rather than a stronger one.
    const boost = isBase(line) ? strength : 1;
    const naturalForLine =
      clampBase && isBase(line) ? standardPourMl * scale : (line.ml ?? 0) * scale;
    const ml = naturalForLine * boost;

    // A missing ingredient reaches neither the glass nor the totals.
    if (line.role === "missing") {
      missing.push(line);
      continue;
    }

    totalMl += ml;
    ethanolMl += ml * (line.abv / 100);

    if (line.dispensed && ml > 0) {
      const target = line.poured_as ?? {
        ingredient_id: line.ingredient_id,
        name: line.name,
      };
      pours.push({
        ...target,
        // The recipe's own wording is kept: a substitution is worth showing,
        // but not at the cost of the drink no longer reading like its recipe.
        askedFor: line.name,
        ml: Math.round(ml * 10) / 10,
      });
    } else {
      byHand.push({ ...line, scaledMl: ml });
    }
  }

  return { pours, byHand, missing, totalMl, ethanolMl };
}

/** Serving size is a property of the recipe, so sizes scale off it. */
export function sizeLadder(servingMl: number): { label: string; ml: number }[] {
  return [
    { label: "Taster", ml: servingMl * 0.25 },
    { label: "Small", ml: servingMl * 0.6 },
    { label: "Standard", ml: servingMl },
    { label: "Large", ml: servingMl * 1.4 },
  ];
}

/**
 * An amount a person can actually measure.
 *
 * Parts are a ratio, not a quantity -- "add 2 parts lemon juice" tells nobody
 * anything -- so a relative amount is reported as the volume it works out to
 * for this particular pour. Absolute amounts are already measurable and are
 * left exactly as the recipe wrote them.
 */
export function measurableAmount(
  line: { unit: UnitName; amount: string },
  scaledMl: number,
  metric = false
): string {
  if (line.unit !== "parts") return line.amount;
  if (!scaledMl) return line.amount;
  // Ounces stop being useful well before a splash, so a small amount is given
  // in millilitres whatever the bar normally reads.
  return scaledMl < 15
    ? `${scaledMl < 1 ? scaledMl.toFixed(1) : Math.round(scaledMl)} ml`
    : formatVolume(scaledMl, metric);
}

/**
 * The picture to show for the current theme.
 *
 * Either variant may be missing, in which case the other is used rather than
 * falling straight through to the placeholder -- one good picture beats none.
 */
export function themedImage(
  light: string,
  dark: string,
  theme: "light" | "dark",
  fallback = ""
): string {
  const preferred = theme === "dark" ? dark : light;
  return preferred || (theme === "dark" ? light : dark) || fallback;
}

/**
 * How big one serving of a recipe is, and whether that is its own business.
 *
 * A recipe written in real amounts already says how big it is -- two ounces of
 * gin and one of vermouth is a three ounce drink -- so asking for a serving
 * size as well only invites the two to disagree. Parts are a ratio and mean
 * nothing on their own, so those recipes do need one.
 */
export function servingSizeOf(ingredients: { value: number; unit: UnitName }[]): {
  derived: boolean;
  ml: number;
} {
  let absoluteMl = 0;
  let hasParts = false;

  for (const line of ingredients) {
    if (line.unit === "parts") {
      hasParts = true;
      continue;
    }
    absoluteMl += unitToMl(line.value, line.unit) ?? 0;
  }

  return hasParts || absoluteMl <= 0
    ? { derived: false, ml: 0 }
    : { derived: true, ml: Math.round(absoluteMl) };
}

/**
 * Whether a recipe is written as a ratio or as real amounts.
 *
 * The difference is not cosmetic: a parts recipe needs a serving size given to
 * it, while one in ml or oz already states its own. Worth showing in a list so
 * the distinction is visible before opening the recipe.
 */
export function recipeUnitKind(ingredients: { value: number; unit: UnitName }[]): {
  kind: "parts" | "absolute" | "empty";
  label: string;
} {
  if (ingredients.length === 0) return { kind: "empty", label: "" };
  if (ingredients.some((i) => i.unit === "parts")) {
    return { kind: "parts", label: "parts" };
  }
  // Report the unit actually used, which reads better than "absolute".
  const measured = ingredients.find((i) => i.unit === "ml" || i.unit === "oz");
  return { kind: "absolute", label: measured?.unit ?? "fixed" };
}

/**
 * The garnishes in a recipe, in the order they are written.
 *
 * Taken from the ingredient's character rather than its unit. A sugar cube is
 * counted in pieces too and is muddled into the drink, not perched on the rim,
 * so "measured in pieces" was never the same question as "is a garnish".
 */
export function garnishes<T extends GarnishLine>(ingredients: T[]): T[] {
  return ingredients.filter((i) => i.type === "garnish");
}

/** All this needs of a recipe line: what it is, how much, and what kind of
 * bottle it came from. */
export interface GarnishLine {
  name: string;
  value: number;
  type: string;
}

/**
 * The closing instruction a recipe's garnishes imply, or null.
 *
 * For a recipe with no method of its own. Derived every time it is shown
 * rather than written into the method, so it cannot drift from the ingredients
 * it describes: change the garnish and the sentence changes with it, with
 * nothing stale left behind.
 *
 * A written method wins outright, which is the same rule `FinishingSteps`
 * follows for by-hand ingredients and for the same reason. An author who wrote
 * the steps down has accounted for the garnish -- a muddled sprig and a
 * perched one are not interchangeable -- and if they left it out, they left it
 * out on purpose.
 *
 * Any step at all, not a step that happens to say "garnish". That was the test
 * before, and it made the rule depend on a word: a method reading "...and
 * finish with the mint" got a second sentence bolted on underneath telling the
 * guest to garnish with mint, while one that used the word got none. The
 * question is whether the recipe has instructions, and a regex over their
 * wording is not that question.
 *
 * Wants the whole method, both sides of the pour. A recipe that garnishes
 * during its setup has still said so.
 */
export function garnishStep(ingredients: GarnishLine[], steps: { text: string }[]): string | null {
  const items = garnishes(ingredients);
  if (items.length === 0) return null;
  if (steps.length > 0) return null;

  const named = items.map((i) => (i.value > 1 ? `${i.value} × ${i.name}` : i.name));
  const list =
    named.length === 1
      ? named[0]
      : `${named.slice(0, -1).join(", ")} and ${named[named.length - 1]}`;

  return `Garnish with ${list}.`;
}
