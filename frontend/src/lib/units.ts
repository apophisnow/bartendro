/**
 * How a number is shown, as opposed to what is stored.
 *
 * The machine pours in millilitres, records millilitres, and is calibrated in
 * millilitres. Nothing here changes any of that. A bar that thinks in ounces
 * flips one switch and reads ounces everywhere -- menu, recipes, orders,
 * reports -- and the database is untouched, which is what makes the switch
 * safe to flip back.
 *
 * Fields that store millilitres are edited in the display unit too. They have
 * to be: a settings page still labelled "(ml)" while the bar is set to ounces
 * is the bug this was meant to fix, not a subtlety worth explaining to whoever
 * is standing at the machine.
 *
 * The hazard that made that tempting is real, though, and is handled rather
 * than avoided. 150 ml shows as 5.1 oz, and 5.1 oz converts back to 151 -- so
 * a field that wrote on every blur would walk a calibrated number a millilitre
 * at a time, just by being clicked. The rule is that a write happens only when
 * the *displayed* number changes: `toDisplayVolume` and `fromDisplayVolume`
 * round-trip exactly in that direction, so clicking through a form touches
 * nothing, while typing 5.2 means 5.2.
 */

export const ML_PER_OZ = 29.5735;
export const LB_PER_KG = 2.2046226;

/** Drop a trailing ".0" without turning 1.25 into 1. */
function trim(n: number, places: number): string {
  return String(Number(n.toFixed(places)));
}

export function mlToOz(ml: number): number {
  return ml / ML_PER_OZ;
}

export function ozToMl(oz: number): number {
  return oz * ML_PER_OZ;
}

export function lbToKg(lb: number): number {
  return lb / LB_PER_KG;
}

export function kgToLb(kg: number): number {
  return kg * LB_PER_KG;
}

/** "ml" or "oz", for a field label or a column heading. */
export function volumeUnit(metric: boolean): string {
  return metric ? "ml" : "oz";
}

export function weightUnit(metric: boolean): string {
  return metric ? "kg" : "lb";
}

/**
 * A volume, in whichever unit the bar reads.
 *
 * Precision follows the size rather than being fixed, because the same
 * function labels a 150 ml drink and a 0.9 ml dash. "0.0 oz" for a dash of
 * bitters is not a measurement, it is a rounding error with a unit on it.
 */
export function formatVolume(ml: number, metric: boolean): string {
  if (metric) return `${trim(ml, ml < 10 ? 1 : 0)} ml`;
  const oz = mlToOz(ml);
  return `${trim(oz, oz < 1 ? 2 : 1)} oz`;
}

/**
 * The same, for a figure large enough that the unit should scale up.
 *
 * `places` is for ounces, which round coarsely: a night's takings of a bottle
 * is a whole number of them, but one 44 ml pour is 1.49 and reads as "1 oz",
 * which is a figure somebody can reconcile with nothing. Millilitres are
 * already finer than the question, so nothing changes there.
 */
export function formatLargeVolume(ml: number, metric: boolean, places = 0): string {
  if (metric) return ml >= 1000 ? `${trim(ml / 1000, 1)} L` : `${Math.round(ml)} ml`;
  return `${trim(mlToOz(ml), places)} oz`;
}

export function formatWeight(lb: number, metric: boolean): string {
  return metric ? `${trim(lbToKg(lb), 1)} kg` : `${trim(lb, 0)} lb`;
}

/** A stored weight in whatever unit is being typed, and back again. */
export function toDisplayWeight(lb: number, metric: boolean): number {
  return metric ? Number(lbToKg(lb).toFixed(1)) : Math.round(lb);
}

export function fromDisplayWeight(shown: number, metric: boolean): number {
  return metric ? Number(kgToLb(shown).toFixed(1)) : shown;
}

/**
 * A stored millilitre figure as it should appear in an editable field.
 *
 * Precision follows the size, the same way `formatVolume` does, and for a
 * sharper reason here than readability. A tenth of an ounce is 3 ml, so a
 * 10 ml test dispense shown as "0.3 oz" cannot be set to 10 ml at all -- the
 * neighbouring values are 9 and 12. Two places below an ounce puts 0.34 back
 * within half a millilitre and gives the small fields real control, while
 * anything a person pours stays at the one decimal they would write.
 */
export function toDisplayVolume(ml: number, metric: boolean): number {
  if (metric) return Math.round(ml);
  const oz = mlToOz(ml);
  return Number(oz.toFixed(oz < 1 ? 2 : 1));
}

/** What to store for a number typed into such a field. */
export function fromDisplayVolume(shown: number, metric: boolean): number {
  return metric ? Math.round(shown) : Math.round(ozToMl(shown));
}

/**
 * What to store for a volume field somebody has finished editing.
 *
 * `null` means write nothing, which is the whole point. 150 ml shows as 5.1 oz
 * and 5.1 oz converts back to 151, so a field that wrote whatever it converted
 * would walk a calibrated pour size a millilitre at a time just by being
 * tabbed through -- and an operator who never touched it would find their
 * standard pour had crept. Comparing what is on screen rather than what is
 * stored is what tells "they typed something" from "they looked at it".
 */
export function volumeEdit(typed: number, storedMl: number, metric: boolean): number | null {
  const shown = toDisplayVolume(storedMl, metric);
  if (typed === shown) return null;
  return fromDisplayVolume(typed, metric);
}

/**
 * What the machine will actually be told, for a field being edited in ounces.
 *
 * Shown beside the box rather than instead of it. The stored figure is what
 * the pumps are calibrated against and what every recipe is written in, so an
 * operator setting a standard pour should be able to see it -- but it is a
 * caption, not the field, which is the part this got wrong before.
 *
 * Undefined when the box is already showing millilitres.
 */
export function alsoIn(ml: number, metric: boolean): string | undefined {
  return metric ? undefined : `${Math.round(ml)} ml`;
}

/**
 * Money.
 *
 * A symbol and two places. There is one bar, it buys in one place, and it is
 * counting what an evening cost rather than filing accounts -- so no locale
 * machinery and no currency codes, which would be a lot of apparatus for a
 * figure that exists to answer "was that party expensive".
 */
export function formatMoney(amount: number, currency = "$"): string {
  const sign = amount < 0 ? "-" : "";
  return `${sign}${currency}${Math.abs(amount).toFixed(2)}`;
}

/**
 * Blood alcohol, always to three places.
 *
 * Never trimmed, because 0.08 and 0.080 are the same number but "0.08" and
 * "0.1" are not the same claim, and this is the one figure here that people
 * compare against a threshold they half-remember.
 */
export function formatBac(bac: number): string {
  return bac.toFixed(3);
}

/**
 * How long until the model says zero, in words.
 *
 * Minutes below an hour, because "0.4 hours" is not how anybody standing at a
 * bar thinks about how long they are staying.
 */
export function formatSoberIn(hours: number): string {
  if (hours <= 0) return "now";
  if (hours < 1) {
    const mins = Math.max(1, Math.round(hours * 60));
    return `${mins} min`;
  }
  const whole = Math.floor(hours);
  const mins = Math.round((hours - whole) * 60);
  if (mins === 0) return `${whole} hr`;
  if (mins === 60) return `${whole + 1} hr`;
  return `${whole} hr ${mins} min`;
}
