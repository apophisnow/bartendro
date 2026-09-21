import type { Drink } from "@/types";

/**
 * What a guest gets instead, when the bar has stopped serving them.
 *
 * One setting, holding one of two kinds of thing: a bottle -- water, a soda --
 * or a whole recipe, so a bar can answer a refused cocktail with a Shirley
 * Temple. One value because it is one control and one decision; two id
 * settings and a rule about which wins would be three states pretending to be
 * four.
 *
 * Stored as "ingredient:90" or "drink:12", and read through here so the
 * stringliness stays in one tested place rather than in every screen that
 * asks. Anything unparseable reads as nothing chosen, which is the same as a
 * bar that never set it: the guest is told no, as they always were.
 */

export type Instead = { kind: "ingredient"; id: number } | { kind: "drink"; id: number } | null;

export function readInstead(stored: string): Instead {
  const [kind, rest] = (stored || "").split(":");
  const id = Number(rest);
  if (!Number.isFinite(id) || id <= 0) return null;
  if (kind === "ingredient" || kind === "drink") return { kind, id };
  return null;
}

export function writeInstead(choice: Instead): string {
  return choice ? `${choice.kind}:${choice.id}` : "";
}

/**
 * How much of a bottle to pour: their glass, less whatever headroom the bar
 * leaves.
 *
 * `glass_capacity_ml` is already the ceiling rather than the brim -- the
 * server applies the headroom rule when it builds the session, so there is one
 * place that knows it and this is not a second one. A glass nobody has
 * measured, and nobody holding one, report 0, and then a drink's worth is the
 * only sensible answer.
 *
 * This is the case a serving size would read oddly for. Somebody cut off is
 * being handed a glass of water, and half a glass of water is a smaller
 * gesture than the one intended.
 */
export function glassOf(capacityMl: number, drinkSizeMl: number): number {
  return capacityMl > 0 ? capacityMl : drinkSizeMl;
}

/**
 * The volumes to pour for a recipe, at its own serving size.
 *
 * Only what the machine can actually deliver. A recipe whose lines are all
 * pumped is the ordinary case for something a bar would choose here, and a
 * line somebody has to add by hand is quietly left out rather than promised:
 * the person this is for has been turned down once already and is not being
 * handed a list of jobs.
 */
export function pourOf(drink: Drink): { ingredient_id: number; ml: number }[] {
  return drink.ingredients
    .filter((line) => line.dispensed && (line.ml ?? 0) > 0)
    .map((line) => ({
      ingredient_id: line.poured_as?.ingredient_id ?? line.ingredient_id,
      ml: line.ml as number,
    }));
}
