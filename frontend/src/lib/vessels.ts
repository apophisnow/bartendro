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
 * Null rather than 0 for a vessel nobody can answer for. "Nobody has said"
 * and "this jug is empty" are different facts, and a bar deciding what to
 * restock needs them apart -- the same argument `cost_per_ml` makes for
 * answering null rather than free.
 *
 * Two ways nobody can answer. No size on it, so there is nothing to be a
 * fraction of. Or nothing has ever gone into it -- a jug that was stood on a
 * pump before anyone said how big it was has a size now and still no fill, and
 * reporting that as 0% says the bar has run out of something it has never
 * poured. Emptied by pouring is the other case entirely, and it keeps the
 * fill it was measured from, so it still reads 0%.
 */
export function percentFull(vessel: {
  capacity_ml: number | null;
  remaining_ml: number;
  filled_ml: number;
}): number | null {
  if (!vessel.capacity_ml || !vessel.filled_ml) return null;
  return Math.max(0, Math.min(100, Math.round((vessel.remaining_ml / vessel.capacity_ml) * 100)));
}

/**
 * Whether anybody has told the machine anything about this vessel.
 *
 * Every pump holding something has a vessel under it now, including on the bar
 * that has never tagged a bottle, never measured one and does not care what
 * anything cost -- that bar loaded its pumps by picking an ingredient, and the
 * vessel is plumbing it did not ask for.
 *
 * So it does not see it. A row with no tag, no shape and no size has nothing
 * to say, and a screen drawing it says nothing in several words: the vessel
 * line under the bottle came out as a bare "never filled" on all fifteen
 * cards.
 *
 * The same shape of rule as `showCost` on the orders page, which hides money
 * entirely until somebody prices a bottle. A feature nobody has told anything
 * hides itself, and arrives the moment there is an answer to show.
 */
export function isDescribed(vessel: {
  capacity_ml: number | null;
  nfc_uid: string;
  type_id: number;
}): boolean {
  // `capacity_ml` is null for a vessel nobody has measured, and the truthiness
  // test covers both that and the 0 an older machine would have sent.
  return !!vessel.capacity_ml || !!vessel.nfc_uid || vessel.type_id > 0;
}

/**
 * When a vessel was last filled, in the roughest terms a bar needs.
 *
 * Coarser than `timeAgo` in lib/dashboard.ts, and not a duplicate of it: that
 * one is read across a room off a wall, where "3 hours ago" is a sentence
 * somebody hears. This is read down a column of fifteen pumps, where the
 * question is which jug is the old one and "3h" answers it in less space.
 *
 * `now` is passed in for the reason `timeAgo` gives -- so the same second
 * serves a whole list, and so this can be tested without a clock.
 */
export function filledAgo(at: number, now = Date.now() / 1000): string {
  if (!at) return "never filled";
  const hours = (now - at) / 3600;
  if (hours < 1) return "filled just now";
  if (hours < 24) return `filled ${Math.round(hours)}h ago`;
  return `filled ${Math.round(hours / 24)}d ago`;
}

/**
 * What to call a vessel, and what to call it second.
 *
 * The shape leads. Somebody standing at pump 5 wants to know it is the 1 L
 * mason jar -- that is the thing they can see, count and go and fetch another
 * of. The tag number is how the machine tells two identical jars apart and
 * almost never how a person does, so it trails, and on this page it is close
 * to useless: a jug is identified by the pump it is standing on.
 *
 * A label somebody wrote on the thing beats the number as the trailer, since
 * it was written there to be read. It does not beat the shape, because "gin 2"
 * says which one and the shape says what it is.
 */
export function vesselNames(vessel: { label: string; type_name: string; nfc_uid: string }): {
  lead: string;
  trail: string;
} {
  const mark = vessel.label || vessel.nfc_uid;
  // A vessel nobody gave a shape has only the mark, and no shape to lead with.
  if (!vessel.type_name) return { lead: mark, trail: "" };
  return { lead: vessel.type_name, trail: mark };
}

/**
 * What a millilitre of the ingredient going into a vessel costs, or null.
 *
 * The catalogue bottle and nothing else, which is what the server prices a
 * fill at -- so the figure the dialog shows is the figure that gets recorded.
 * There is no way to type a price onto a vessel, and the one place a price is
 * ever said is the ingredient.
 *
 * The bug this replaces: the cost box started at the whole bottle's price and
 * stayed there while the amount beside it was changed, so 500 ml out of a
 * 750 ml bottle went in costing a whole bottle and every drink poured from it
 * was half again too expensive.
 *
 * Not to be used for what is *already* in a vessel: that keeps the rate it was
 * stamped with when it went in -- `cost` over `filled_ml` -- which is what
 * makes a catalogue re-price leave tonight's jug alone. See `stampedRate`.
 *
 * Null rather than 0 where nobody has priced it, for the reason `percentFull`
 * gives above: unpriced and free are different answers.
 */
export function pricePerMl(
  bottle?: { bottle_ml?: number; bottle_cost?: number } | null
): number | null {
  const ml = bottle?.bottle_ml || 0;
  const cost = bottle?.bottle_cost || 0;
  if (ml > 0 && cost > 0) return cost / ml;
  return null;
}

/**
 * What a millilitre of what is already in this vessel cost, or null.
 *
 * The rate it was filled at, worked out once and written down as a total
 * against an amount. A top-up is a blend of this and today's catalogue rate,
 * and this half is the half that does not move when the catalogue does.
 */
export function stampedRate(vessel: { cost: number; filled_ml: number }): number | null {
  if (vessel.filled_ml > 0 && vessel.cost > 0) return vessel.cost / vessel.filled_ml;
  return null;
}
