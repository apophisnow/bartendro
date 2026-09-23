import type { Vessel } from "@/types";

/**
 * Bottles on the shelf that are the same bottle, folded into one row.
 *
 * A case of six arrives as six rows, because six is what is standing in the
 * cupboard: two of them can be half empty and one can be on pump 4, and a
 * single row with a number in it cannot say either. But six identical lines
 * reading "Citrus Vodka · 750 ml" is a list nobody can scan, and it grows
 * every time somebody buys a case.
 *
 * So the rows stay and the *screen* counts them. What that costs is exactly
 * one rule: two bottles fold together only when nothing on the row could tell
 * them apart, which is also when it does not matter which of them you pick up.
 */

/** One row of the shelf: a bottle, and how many of it there are. */
export interface ShelfGroup {
  /** Stable across re-reads, so React keeps the row it already drew. */
  key: string;
  /** The one that stands for the group. Dragging the row moves this one. */
  vessel: Vessel;
  count: number;
}

/**
 * What makes two bottles interchangeable.
 *
 * Every field the row draws, and one it does not: `cost`, because a case
 * bought on offer and one bought at list are not the same stock however alike
 * they look.
 *
 * **The label is part of the key, not a bar to grouping.** It was a bar, on
 * the thought that a bottle somebody wrote on is asking to be kept apart --
 * which is true of "gin 2" against "gin 3" and false of six bottles a case
 * that all say "Gin". A label somebody typed once for the whole case is the
 * commonest thing in the box, and it kept every case from folding at all.
 * In the key it separates the two that differ and folds the six that do not,
 * which is what the field was for either way round.
 *
 * A tagged bottle is still never in here, and that one is not a near miss: a
 * tag is an identity, somebody put a sticker on *that* one so they could find
 * it again, and "6×" over six identities hides which of them a drag is about.
 */
function sameness(vessel: Vessel): string | null {
  if (vessel.nfc_uid) return null;
  return [
    vessel.ingredient_id,
    vessel.capacity_ml ?? "",
    vessel.type_id,
    vessel.remaining_ml,
    vessel.cost,
    vessel.label,
  ].join("/");
}

/**
 * The shelf as it is drawn: in the order given, with duplicates folded in.
 *
 * A group sits where its first member sat, so folding never reorders a shelf
 * somebody is looking at -- and a bottle that leaves a group of six simply
 * leaves a group of five behind it.
 */
export function shelfGroups(vessels: Vessel[]): ShelfGroup[] {
  const groups: ShelfGroup[] = [];
  const byKind = new Map<string, ShelfGroup>();

  for (const vessel of vessels) {
    const kind = sameness(vessel);
    const seen = kind === null ? undefined : byKind.get(kind);
    if (seen) {
      seen.count += 1;
      continue;
    }
    // Keyed by the id of whichever one arrived first rather than by the
    // sameness string, so a group whose members change keeps its identity to
    // React only while the bottle it is drawn from is still there.
    const group: ShelfGroup = { key: `vessel-${vessel.id}`, vessel, count: 1 };
    if (kind !== null) byKind.set(kind, group);
    groups.push(group);
  }
  return groups;
}
