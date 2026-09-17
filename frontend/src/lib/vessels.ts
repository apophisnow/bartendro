/**
 * Arithmetic about what is in a vessel.
 *
 * In a file of its own rather than beside the page that shows it, for the
 * reason lib/adminRoutes.ts gives: a module that exports a component cannot
 * also export a helper without fast refresh giving up on it.
 */

/**
 * How full a vessel is, as a percentage, or null when nobody can say.
 *
 * Counted rather than measured -- what went in, less what has been poured out
 * -- so it is an estimate, and the screens that show it round hard to say so.
 *
 * Null rather than 0 for a vessel with no size on it. "Nobody has measured
 * this jug" and "this jug is empty" are different facts, and a bar deciding
 * what to restock needs them apart -- the same argument `cost_per_ml` makes
 * for answering null rather than free.
 */
export function percentFull(vessel: { capacity_ml: number; remaining_ml: number }): number | null {
  if (!vessel.capacity_ml) return null;
  return Math.max(0, Math.min(100, Math.round((vessel.remaining_ml / vessel.capacity_ml) * 100)));
}
