import type { DraftIngredientState, Drink, RecipeDraftState } from "@/types";

/**
 * A recipe on its way in and out of the editor.
 *
 * Small, and here rather than in the page for one reason: it is the seam
 * between what the machine reports about a drink and what the editor will
 * write back, and the two are not the same set of facts. A drink arrives
 * carrying what it *is* and also what the machine can do with it tonight, and
 * only the first half is the recipe's.
 */

export const EMPTY_LINE: DraftIngredientState = {
  ingredient_id: 0,
  value: 1,
  unit: "parts",
  step: null,
  manual: false,
};

export function newDraft(): RecipeDraftState {
  return {
    id: 0,
    name: "",
    desc: "",
    style_id: 0,
    sugg_size: 120,
    available: true,
    image_light: "",
    image_dark: "",
    steps: [],
    ingredients: [],
    // The machine pours first until somebody says otherwise, which is what
    // every recipe written before this did.
    steps_before_pour: 0,
  };
}

/** A saved drink, back into the shape the editor and the save endpoint use. */
export function draftFrom(drink: Drink): RecipeDraftState {
  const stepIndex = new Map(drink.steps.map((s, i) => [s.id, i]));
  return {
    id: drink.id,
    name: drink.name,
    desc: drink.desc,
    style_id: drink.style_id,
    sugg_size: drink.sugg_size,
    // `on_menu` is the stored flag, and the one the editor writes back.
    // `available` beside it is a different question, which the machine
    // answers for itself: whether the bottles are loaded to pour this
    // tonight. Reading that one here put "missing stock" into the switch and
    // then saved it, so editing an out-of-stock recipe quietly took the drink
    // off the menu.
    available: drink.on_menu,
    image_light: drink.image_light,
    image_dark: drink.image_dark,
    steps: drink.steps.map((s) => ({ text: s.text })),
    steps_before_pour: drink.steps_before_pour,
    ingredients: drink.ingredients.map((i) => ({
      ingredient_id: i.ingredient_id,
      ...(i.choice ? { choice: i.choice } : {}),
      value: i.value,
      unit: i.unit,
      step: i.step_id !== null ? (stepIndex.get(i.step_id) ?? null) : null,
      // The recipe as written, which is the only one of the wire's four
      // by-hand-ish fields that survives a round trip. `manual` there means
      // "nobody is pumping this", which is equally true of a bottle that is
      // simply not loaded, and `dispensed` is its exact negation -- so the
      // `manual && dispensed` this used to compute was false for every line
      // ever sent. A recipe opened in the editor showed every ingredient as
      // machine-poured, and saving it wrote that back over whatever the
      // recipe actually said.
      manual: i.by_hand,
    })),
  };
}
