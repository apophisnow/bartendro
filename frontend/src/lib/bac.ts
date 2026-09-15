/**
 * How a blood-alcohol guess should be described in words.
 *
 * Kept away from the components because the wording is the part that matters
 * most and the part most worth testing. A number on a drinks robot next to a
 * button that pours more has to read as a toy, every time, at every value --
 * and the temptation to write "you are fine to drive" at the bottom of the
 * range is exactly what must not be in a component nobody tests.
 *
 * Nothing here ever says anyone is safe, sober, or able to drive. The bands
 * describe what the model claims, not what the person should do.
 */

export interface Band {
  /** A short label for the number itself. */
  label: string;
  /** Tailwind text colour for the figure. */
  tone: string;
}

/**
 * Where a figure sits, in the model's own terms.
 *
 * The top band's threshold is 0.08 because that is the number people have
 * heard of, and being near it is worth saying plainly. It is still not advice:
 * the estimate has no idea what somebody drank elsewhere.
 */
export function band(bac: number): Band {
  if (bac <= 0) return { label: "nothing showing", tone: "text-muted-foreground" };
  if (bac < 0.02) return { label: "barely anything", tone: "text-muted-foreground" };
  if (bac < 0.05) return { label: "a drink or two in", tone: "text-foreground" };
  if (bac < 0.08) return { label: "well into the evening", tone: "text-amber-500" };
  if (bac < 0.15) return { label: "over the usual limit", tone: "text-orange-500" };
  return { label: "have some water", tone: "text-red-500" };
}

/**
 * What the figure was worked out from, said out loud.
 *
 * A number from somebody's own weight and a number from a default 140 lb man
 * are different claims. Returning null when nothing was assumed keeps the
 * caller from printing a disclaimer that does not apply.
 */
export function assumptionNote(
  estimate: { assumed_weight: boolean; assumed_sex: boolean; weight_lb: number; sex: string },
  weightLabel: string
): string | null {
  const { assumed_weight, assumed_sex } = estimate;
  if (!assumed_weight && !assumed_sex) return null;
  if (assumed_weight && assumed_sex) {
    return `Assuming ${weightLabel} and ${estimate.sex}, because you have not said.`;
  }
  if (assumed_weight) return `Assuming ${weightLabel}, because you have not said.`;
  return `Assuming ${estimate.sex}, because you have not said.`;
}
