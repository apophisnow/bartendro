/**
 * Choosing a drink for someone who did not want to choose.
 *
 * Pulled out of the button because picking at random has more edges than it
 * looks: pressing it must always leave a drink on screen, and must not hand
 * back the one already showing, or it reads as having done nothing at all --
 * or worse, as having broken.
 */
export function pickLucky<T extends { id: number }>(
  available: T[],
  current: T | null,
  random: () => number = Math.random
): T | null {
  if (available.length === 0) return null;

  // Anything but what is already on screen, unless that is all there is.
  const others = available.filter((d) => d.id !== current?.id);
  const pool = others.length > 0 ? others : available;

  return pool[Math.floor(random() * pool.length)] ?? pool[0];
}

/**
 * What pressing "feeling lucky" turns out to mean.
 *
 * Either a drink off the menu, or -- when the bar has asked for it, the dice
 * agree, and there is actually a tequila plumbed in -- a shot nobody ordered.
 *
 * All three conditions are checked here rather than at the screen, because
 * "chance" plus "is it loaded" plus "is it switched on" is exactly the kind of
 * three-way condition that gets half-written at a call site. The roll is
 * injectable so the surprise can be tested without waiting for one.
 */
export type LuckyChoice<T> =
  | { kind: "drink"; drink: T; ingredientId: 0 }
  /** No drink, because there is no recipe: it is one ingredient in a glass. */
  | { kind: "tequila"; drink: null; ingredientId: number };

export interface BillMurray {
  /** Whether the bar has asked for this at all. */
  enabled: boolean;
  /** Percent of presses that go this way. */
  chance: number;
  /** The tequila that is plumbed in, or 0 if none is. */
  ingredientId: number;
}

export function pickLuckyOutcome<T extends { id: number }>(
  available: T[],
  current: T | null,
  murray: BillMurray,
  random: () => number = Math.random
): LuckyChoice<T> | null {
  // Asked first, because it can fire on a machine with nothing pourable on the
  // menu at all: a lone bottle of tequila is still a shot of tequila.
  if (
    murray.enabled &&
    murray.ingredientId > 0 &&
    murray.chance > 0 &&
    random() * 100 < murray.chance
  ) {
    return { kind: "tequila", drink: null, ingredientId: murray.ingredientId };
  }

  const drink = pickLucky(available, current, random);
  if (!drink) return null;
  return { kind: "drink", drink, ingredientId: 0 };
}
