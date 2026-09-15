/**
 * How a number is shown, as opposed to what is stored.
 *
 * The machine pours in millilitres, records millilitres, and is calibrated in
 * millilitres. Nothing here changes any of that. A bar that thinks in ounces
 * flips one switch and reads ounces everywhere -- menu, recipes, orders,
 * reports -- and the database is untouched, which is what makes the switch
 * safe to flip back.
 *
 * That is also why editing is deliberately not symmetrical. A field that
 * *stores* millilitres stays in millilitres even when the display unit is
 * ounces: round-tripping 44 ml through 1.5 oz and back gives 44.36, and doing
 * that on every save walks a calibrated number away from where somebody put
 * it. Those fields show the conversion alongside instead, which is what
 * `alsoIn` is for.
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

/** The same, for a figure large enough that the unit should scale up. */
export function formatLargeVolume(ml: number, metric: boolean): string {
  if (metric) return ml >= 1000 ? `${trim(ml / 1000, 1)} L` : `${Math.round(ml)} ml`;
  return `${trim(mlToOz(ml), 0)} oz`;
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
 * The other unit, for a field that is stored in millilitres and stays that
 * way. Undefined when the field is already in the unit being read, so the
 * caller can leave the hint off rather than print "150 ml is 150 ml".
 */
export function alsoIn(ml: number, metric: boolean): string | undefined {
  if (metric) return undefined;
  return `${Math.round(ml)} ml is ${formatVolume(ml, false)}`;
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
