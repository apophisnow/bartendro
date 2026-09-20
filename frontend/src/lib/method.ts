/**
 * A recipe's method, either side of the machine's turn.
 *
 * `drink.steps_before_pour` says how far down the list the pour comes. Above
 * it is preparation -- a shaker under the spout, ice in it, the egg white --
 * and below it is finishing. The two groups fall out of the ordering that was
 * always there, rather than out of a second kind of step.
 *
 * In lib/ rather than beside the components that draw it, for the reason
 * lib/vessels.ts gives: a module exporting a component cannot also export a
 * helper without fast refresh giving up on it. Four callers want this anyway
 * -- the card, the two modals and the lucky filter -- and only one of them is
 * a component.
 */

import type { Drink, DrinkIngredient, DrinkStep } from "@/types";

/** A by-hand line as `planPour` returns it: the recipe line, plus its size. */
type HandLine = DrinkIngredient & { scaledMl: number };

export interface Method {
  /** Steps before the pour, and the lines they consume. */
  before: DrinkStep[];
  beforeByHand: HandLine[];
  /** Steps after it, and everything not claimed above. */
  after: DrinkStep[];
  afterByHand: HandLine[];
}

/**
 * Whether anybody has to do something before this one can pour.
 *
 * Named, rather than left as the comparison, because two places ask it -- the
 * gate in front of the pour and the list "I'm feeling lucky" picks from -- and
 * two spellings of one rule is how they come to disagree.
 */
export function needsPreparation(drink: { steps_before_pour?: number }): boolean {
  return (drink.steps_before_pour ?? 0) > 0;
}

/**
 * Split a method at the pour.
 *
 * A by-hand line goes with the step that consumes it, so marking a step as
 * preparation moves its ingredients with it: an egg white pointing at "fill
 * the shaker" is asked for while the shaker is being filled, rather than
 * afterwards over a finished drink. A line attached to no step goes after,
 * which is where every line went before any of this existed.
 *
 * Clamped rather than trusted. The count comes from the machine and the steps
 * come with it, but they are two fields in one payload and a stale one should
 * split the list oddly rather than index off the end of it.
 */
export function methodSplit(
  drink: Pick<Drink, "steps"> & { steps_before_pour?: number },
  byHand: HandLine[] = []
): Method {
  const steps = drink.steps ?? [];
  const at = Math.max(0, Math.min(steps.length, drink.steps_before_pour ?? 0));

  const before = steps.slice(0, at);
  const beforeIds = new Set(before.map((s) => s.id));

  return {
    before,
    after: steps.slice(at),
    beforeByHand: byHand.filter((line) => isIn(line, beforeIds)),
    afterByHand: byHand.filter((line) => !isIn(line, beforeIds)),
  };
}

/** Whether this line is consumed by one of those steps. */
function isIn(line: HandLine, ids: Set<number>): boolean {
  // Null for a line the recipe never attached to a step, which is most of
  // them: those belong after, with the drink.
  return line.step_id != null && ids.has(line.step_id);
}
