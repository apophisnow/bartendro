/**
 * What the Popular section holds.
 *
 * A section nobody filled: the machine works it out from what has been poured.
 * The rule lived inside the customer menu, which was fine while the menu was
 * the only screen that drew it -- and stopped being fine the moment the
 * arranger had to show the operator the same list. Two copies of a ranking
 * rule are two rankings.
 *
 * Structurally typed rather than taking the generated `Drink`, like
 * lib/menuOrder.ts beside it, so the rule can be tested without the wire
 * shapes or a DOM.
 */

/** How far back "popular" looks when there is enough history to say. */
export const TRENDING_HOURS = 24 * 7;

/** How many drinks the section holds at most. */
export const POPULAR_COUNT = 5;

/** The least a drink has to say about itself to be ranked. */
export interface Poured {
  id: number;
  name: string;
  /** Whether the machine could pour it right now. */
  available: boolean;
  /** Whether the bar has it on the menu at all. */
  on_menu: boolean;
  /** Every pour since the machine was built. */
  pour_count: number;
}

/** What GET /ws/trending answers, as much of it as this needs. */
export interface Trend {
  drinks: { drink_id: number; count: number }[];
}

/** Pours per drink over the trending window, by drink id. */
export function recentCounts(trend: Trend): Map<number, number> {
  return new Map(trend.drinks.map((d) => [d.drink_id, d.count]));
}

/**
 * The most-poured drinks, highest first.
 *
 * Recent pours when there are any at all, and the all-time count otherwise --
 * a machine at the start of a party has no last-week to go on, and a menu
 * whose Popular section is empty until somebody orders something is a menu
 * with a hole in it. Nothing that cannot be poured, because a section of
 * refusals is worse than no section.
 *
 * `on_menu` is in here for the arranger's sake: it lists recipes the bar has
 * taken off the menu, and a drink nobody can order has no business being
 * shown as popular. The customer menu is never sent those, so the term
 * changes nothing there -- which is the point of the rule living in one place.
 */
export function popularDrinks<T extends Poured>(
  drinks: T[],
  recent: ReadonlyMap<number, number>,
  limit: number = POPULAR_COUNT
): T[] {
  const trending = recent.size > 0;
  const score = (d: T) => (trending ? (recent.get(d.id) ?? 0) : d.pour_count);

  return drinks
    .filter((d) => d.on_menu && d.available && score(d) > 0)
    .sort(
      (a, b) =>
        // Ties break on the name rather than on whatever order the drinks
        // arrived in. Two screens asking the same question of two differently
        // sorted lists would otherwise get two different answers, and the
        // arranger would show an order the menu does not.
        score(b) - score(a) || a.name.localeCompare(b.name, undefined, { sensitivity: "base" })
    )
    .slice(0, limit);
}
