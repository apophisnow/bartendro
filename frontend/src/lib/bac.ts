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
  /** A short name for the stage the figure sits in. */
  label: string;
  /** What that stage is described as doing to a person. */
  effect: string;
  /** Tailwind classes for the figure itself. */
  tone: string;
}

//: The number almost everyone has heard of: the legal driving limit across
//: most of the United States. It is not what this estimate is for and the
//: screens say so -- but it is the threshold a reader is measuring the figure
//: against whether or not anybody invited them to, so it is where the colour
//: turns red rather than somewhere further up that would read as permission.
export const LIMIT = 0.08;

/**
 * Where a figure sits, in the model's own terms.
 *
 * The bands and their effects follow the published chart of stages -- the same
 * one every "what does 0.15 feel like" page reproduces -- so a reader
 * comparing this against whatever they looked up gets the same answer.
 *
 * Amber on the approach, red from the limit up, and red all the way after. A
 * scale that went orange at the limit and saved red for later would be telling
 * somebody at 0.10 that they were not yet at the serious end.
 *
 * The word "legal" is deliberately absent. The chart calls 0.08-0.099 the
 * legal limit zone, and a tired reader glancing at "legal limit" next to their
 * own number can take it for a clearance -- which is the one reading this must
 * never support. "Over the limit" says the same thing and cannot be misread.
 *
 * Still not advice, at any value. These are population averages with a stated
 * uncertainty of about a fifth either way, the estimate feeding them has no
 * idea what anybody drank elsewhere, and a guess landing under a line says
 * nothing about whether the person reading it is under it.
 */
export function band(bac: number): Band {
  if (bac <= 0) {
    return { label: "nothing showing", effect: "", tone: "text-muted-foreground" };
  }
  if (bac < 0.03) {
    return {
      label: "barely anything",
      effect: "No change anybody could see.",
      tone: "text-muted-foreground",
    };
  }
  if (bac < 0.06) {
    return {
      label: "mild euphoria",
      effect: "Relaxed and warm, inhibitions loosening.",
      tone: "text-foreground",
    };
  }
  if (bac < LIMIT) {
    return {
      label: "buzzed",
      effect: "Balance affected, reactions noticeably slower, vision starting to blur.",
      tone: "text-amber-500",
    };
  }
  if (bac < 0.1) {
    return {
      label: "over the limit",
      effect: "Coordination clearly impaired, speech beginning to slur.",
      tone: "text-red-500",
    };
  }
  if (bac < 0.15) {
    return {
      label: "clearly drunk",
      effect: "Slurred speech, nausea, motor control badly impaired.",
      tone: "text-red-500",
    };
  }
  if (bac < 0.2) {
    return {
      label: "seriously impaired",
      effect: "Vomiting likely, gross motor control lost, may not be able to walk unassisted.",
      tone: "text-red-500 font-semibold",
    };
  }
  if (bac < 0.3) {
    return {
      label: "stupor",
      effect: "Near or complete loss of consciousness, unresponsive. Stay with them.",
      tone: "text-red-600 font-bold",
    };
  }
  if (bac < 0.4) {
    return {
      label: "coma risk",
      effect: "Breathing suppressed, skin pale or bluish. This is an emergency.",
      tone: "text-red-600 font-bold",
    };
  }
  return {
    label: "life-threatening",
    effect: "Respiratory failure and cardiac arrest. Call an ambulance.",
    tone: "text-red-600 font-bold",
  };
}

/**
 * How long until the estimate falls back under the bar's cutoff.
 *
 * The burn rate is not repeated here. The server already sends how long it
 * thinks the whole lot takes to clear, so the rate it used can be recovered
 * from that -- which keeps one number in one place rather than a constant on
 * each side of the wire, quietly disagreeing after somebody tunes one of them.
 *
 * Null when they are not over it, so a caller cannot print a wait for
 * somebody who is not waiting.
 */
export function hoursUntilUnder(
  estimate: { bac: number; sober_in_hours: number },
  cutoff: number
): number | null {
  if (cutoff <= 0 || estimate.bac <= cutoff || estimate.bac <= 0) return null;
  return estimate.sober_in_hours * (1 - cutoff / estimate.bac);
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

/**
 * Whether the bar's warning level has been passed, and what to say about it.
 *
 * Two independent numbers, and the order between them is not enforced
 * anywhere -- so this is where it has to be handled. Past the cutoff there is
 * nothing to warn about: the pour was refused, the refusal already says the
 * figure, and a warning on top of it would be the machine saying the same
 * thing twice in a softer voice.
 *
 * The wording states the figure and the line it crossed, and stops. No advice
 * and no reassurance: the same rule the bands follow, and it matters more
 * here, because this one arrives unprompted next to a drink somebody is
 * already holding. What the stage is said to do to a person is `band`, which
 * the caller shows alongside -- descriptive, from the published chart, and
 * still not a recommendation.
 */
export function warningFor(bac: number, warn: number, cutoff: number): string | null {
  if (warn <= 0 || bac < warn) return null;
  if (cutoff > 0 && bac >= cutoff) return null;
  return `Estimated at ${bac.toFixed(3)}, past the bar's warning level of ${warn.toFixed(3)}.`;
}

/** What the bar does for somebody it has just turned down. */
export type WaterMode = "no" | "told" | "quiet";

/**
 * What to do about a pour the machine refused.
 *
 * "elsewhere" means it was not the limit at all and the error belongs on
 * screen as usual, which is most refusals: an empty bottle, a full glass, a
 * pump that did not answer.
 *
 * "quiet" is the only case that says nothing about why. It needs the water to
 * have actually poured -- a bar that asked for water and has none plumbed gets
 * the notice instead, because the alternative is a press that appears to do
 * nothing at all.
 */
export function afterRefusal(
  bac: number,
  cutoff: number,
  mode: WaterMode,
  watered: boolean
): "elsewhere" | "quiet" | "tell" {
  if (cutoff <= 0 || bac < cutoff) return "elsewhere";
  return mode === "quiet" && watered ? "quiet" : "tell";
}
