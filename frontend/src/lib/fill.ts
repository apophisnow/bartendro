/**
 * How much of a drink will go in the glass.
 *
 * A glass with a tag in its base can say how big it is, and once the machine
 * knows both numbers there is no excuse for pouring 340 ml into a 250 ml
 * tumbler: the difference goes on the bar, and what did land in the glass is
 * not the drink anybody chose.
 *
 * The answer to a drink that will not fit is the same drink smaller, never a
 * different one. Scaling everything by the same factor is what keeps it the
 * drink on the menu -- filling a short glass by leaving the mixer out would be
 * a machine quietly serving something nobody ordered.
 */

export interface Pour {
  ingredient_id: number;
  ml: number;
}

/** What the whole drink adds up to. */
export function totalMl(pours: Pour[]): number {
  return pours.reduce((sum, p) => sum + (p.ml > 0 ? p.ml : 0), 0);
}

/**
 * Whether a drink this size is more than the glass will hold.
 *
 * A capacity of 0 is every glass nobody has measured and every hand holding
 * none, and both mean the ceiling this machine has always had: none.
 */
export function overflows(total: number, capacityMl: number): boolean {
  if (!(capacityMl > 0)) return false;
  return total > capacityMl;
}

/**
 * The same drink, in the largest size that fits. Null when there is no such
 * size.
 *
 * Floored rather than rounded, so the result is under the capacity and not a
 * millilitre over it -- the whole point is a glass that does not overflow.
 *
 * Null when any ingredient floors away to nothing. A drink that cannot be made
 * this small without leaving something out cannot be made this small at all:
 * dropping the bitters from a 5 ml dash is not a smaller drink, it is another
 * drink, and offering it under the first one's name is the machine lying about
 * what it poured.
 */
export function scaledToFit(pours: Pour[], capacityMl: number): Pour[] | null {
  const total = totalMl(pours);
  if (total <= 0 || !(capacityMl > 0)) return null;

  // Never scaled up: this is asked only of a drink that does not fit, and a
  // glass with room to spare is not an invitation to pour a bigger one.
  const scale = Math.min(1, capacityMl / total);
  const scaled = pours.map((p) => ({ ...p, ml: Math.floor(p.ml * scale) }));

  if (scaled.some((p, i) => pours[i].ml > 0 && p.ml <= 0)) return null;
  if (totalMl(scaled) <= 0) return null;
  return scaled;
}
