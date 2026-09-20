import { arrayMove } from "@dnd-kit/sortable";
import type { Ingredient, IngredientPlacement } from "@/types";

/**
 * The ingredient tree: what a thing is, and what may be poured instead.
 *
 * One tree of "is a" -- Absolut Citron under Citrus Vodka under Vodka. A recipe
 * names the most generic node that will work, and the machine pours whatever is
 * loaded beneath it. Siblings satisfy each other for free: a recipe asking for
 * Citrus Vodka reaches every citrus vodka because it asked at that height, not
 * because anything was marked equivalent.
 *
 * The one exception is an edge cleared of `can_substitute`, which blocks descent
 * through it and takes the whole branch below with it. That is how Citrus Vodka
 * stops standing in for plain Vodka while still being satisfied by Absolut
 * Citron itself.
 *
 * Sibling order is the substitution preference, which is why dragging rows
 * around is the same act as ranking them.
 */

export const ROOT = 0;

/** One step of nesting, in pixels. Also the width of one notch of drag. */
export const INDENT = 24;

/** An ingredient with nothing said about it yet, as the editor starts one. */
export const EMPTY_INGREDIENT: Partial<Ingredient> = {
  image_light: "",
  image_dark: "",
  name: "",
  name_pattern: "",
  brand: "",
  desc: "",
  abv: 0,
  character: 0,
  type: 0,
  external: false,
  bottle_ml: 0,
  bottle_cost: 0,
  parent_id: 0,
  can_substitute: true,
  substitute_rank: 0,
  exclude_from_shots: false,
};

/**
 * A new bottle filed under a category, seeded from it.
 *
 * Everything about the liquid comes down: a bourbon filed under Whiskey is a
 * spirit at roughly whiskey strength, of the same kind, tasting of the same
 * thing, poured the same way, in the same size of bottle at about the same
 * price. Retyping all of that for every bottle is work the tree already knows
 * the answer to, and every one of them sits in the form ready to be changed.
 *
 * What does not come down:
 *
 * - **The names.** A bottle is a different bottle, and inheriting "Whiskey"
 *   as a starting point would mean the first thing anybody does is clear it.
 * - **The pictures.** Not a judgement about labels: a stored picture's address
 *   is built from the row id, so two rows holding one address are two rows
 *   sharing one file, and removing either picture deletes the other's.
 * - **Its place among its siblings.** `substitute_rank` is about the order of
 *   the children, not about the parent, and a new one goes on the end.
 */
export function childOf(parent: Ingredient): Partial<Ingredient> {
  return {
    ...EMPTY_INGREDIENT,
    parent_id: parent.id,
    abv: parent.abv ?? 0,
    character: parent.character ?? 0,
    type: parent.type ?? 0,
    external: Boolean(parent.external),
    // A category kept off the shots list is kept off it for a reason that is
    // just as true of the bottles inside it -- the liqueur that belongs in a
    // drink and nowhere near a glass on its own.
    exclude_from_shots: Boolean(parent.exclude_from_shots),
    // The figures, not the date beside them: the server stamps that when a
    // price is set, so this bottle gets priced today rather than claiming the
    // category's paperwork.
    bottle_ml: parent.bottle_ml ?? 0,
    bottle_cost: parent.bottle_cost ?? 0,
  };
}

export interface FlatNode {
  id: number;
  item: Ingredient;
  parentId: number;
  depth: number;
  childCount: number;
}

/**
 * One structural change, as the bulk endpoint wants it.
 *
 * Generated from the endpoint's own model rather than written out again: a row
 * this file builds is a row the server will accept, and an absent field means
 * the same thing at both ends -- leave it as it was.
 */
export type BulkRow = IngredientPlacement;

function compare(a: Ingredient, b: Ingredient): number {
  const rank = (a.substitute_rank ?? 0) - (b.substitute_rank ?? 0);
  if (rank !== 0) return rank;
  return a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
}

export function childrenOf(list: Ingredient[], parentId: number): Ingredient[] {
  return list.filter((i) => (i.parent_id || 0) === parentId).sort(compare);
}

/**
 * Re-root anything filed under an ingredient that no longer exists.
 *
 * A dangling parent would drop the row out of the tree altogether -- present in
 * the database, absent from every screen, which is the worst way for this to
 * fail.
 */
export function reparentOrphans(list: Ingredient[]): Ingredient[] {
  const ids = new Set(list.map((i) => i.id));
  return list.map((i) => (i.parent_id && !ids.has(i.parent_id) ? { ...i, parent_id: ROOT } : i));
}

/** Depth-first, in sibling order, skipping what is collapsed or filtered out. */
export function flatten(
  list: Ingredient[],
  collapsed: Set<number>,
  opts?: { skip?: Set<number>; only?: Set<number> }
): FlatNode[] {
  const out: FlatNode[] = [];

  const walk = (parentId: number, depth: number) => {
    for (const item of childrenOf(list, parentId)) {
      if (opts?.skip?.has(item.id)) continue;
      if (opts?.only && !opts.only.has(item.id)) continue;
      const kids = childrenOf(list, item.id);
      out.push({ id: item.id, item, parentId, depth, childCount: kids.length });
      if (kids.length && !collapsed.has(item.id)) walk(item.id, depth + 1);
    }
  };

  walk(ROOT, 0);
  return out;
}

export function descendantIds(list: Ingredient[], id: number): Set<number> {
  const out = new Set<number>();
  const walk = (parentId: number) => {
    for (const child of childrenOf(list, parentId)) {
      if (out.has(child.id)) continue;
      out.add(child.id);
      walk(child.id);
    }
  };
  walk(id);
  return out;
}

/** Ancestors, outermost first: [Whiskey, Bourbon] for Eagle Rare. */
export function pathOf(list: Ingredient[], id: number): Ingredient[] {
  const byId = new Map(list.map((i) => [i.id, i]));
  const out: Ingredient[] = [];
  const seen = new Set<number>([id]);
  let node = byId.get(id);

  while (node?.parent_id && !seen.has(node.parent_id)) {
    seen.add(node.parent_id);
    const parent = byId.get(node.parent_id);
    if (!parent) break;
    out.unshift(parent);
    node = parent;
  }

  return out;
}

/**
 * What the machine would pour for `id` right now, or null if nothing can.
 *
 * Deliberately the same walk as the server's resolver: exact match first, then
 * depth-first through substitutable children in preference order. Kept in step
 * with bartendro/substitution.py -- this is what the editor shows as the
 * consequence of a flag, so it being a guess would be worse than showing
 * nothing.
 */
export function resolvedPour(
  list: Ingredient[],
  id: number,
  loaded: Set<number>
): Ingredient | null {
  const byId = new Map(list.map((i) => [i.id, i]));
  const start = byId.get(id);
  if (!start) return null;
  if (loaded.has(id)) return start;

  const seen = new Set<number>([id]);

  const walk = (parentId: number): Ingredient | null => {
    for (const child of childrenOf(list, parentId)) {
      if (child.can_substitute === false || seen.has(child.id)) continue;
      seen.add(child.id);
      if (loaded.has(child.id)) return child;
      const deeper = walk(child.id);
      if (deeper) return deeper;
    }
    return null;
  };

  return walk(id);
}

/** Ids that match the query, plus every ancestor, so the tree stays readable. */
export function matching(list: Ingredient[], query: string): Set<number> {
  const needle = query.trim().toLowerCase();
  const out = new Set<number>();
  if (!needle) return out;

  for (const item of list) {
    const hay = `${item.name} ${item.brand ?? ""}`.toLowerCase();
    if (!hay.includes(needle)) continue;
    out.add(item.id);
    for (const ancestor of pathOf(list, item.id)) out.add(ancestor.id);
  }

  return out;
}

export interface Projection {
  depth: number;
  parentId: number;
  /** The sibling to land after; 0 means first among them. */
  afterId: number;
}

/**
 * Where a dragged row would land, from how far right it has been pulled.
 *
 * Horizontal offset picks the depth, which is what makes one gesture express
 * both relationships: drag straight down to reorder among siblings, drag right
 * to file under the row above. The depth is clamped to what the neighbours
 * allow, so a row can never land somewhere the tree could not draw.
 */
export function project(
  flat: FlatNode[],
  activeId: number,
  overId: number,
  offsetX: number,
  indent: number
): Projection {
  const activeIndex = flat.findIndex((n) => n.id === activeId);
  const overIndex = flat.findIndex((n) => n.id === overId);
  if (activeIndex === -1 || overIndex === -1) {
    return { depth: 0, parentId: ROOT, afterId: ROOT };
  }

  const moved = arrayMove(flat, activeIndex, overIndex);
  const previous = moved[overIndex - 1];
  const next = moved[overIndex + 1];

  const projected = flat[activeIndex].depth + Math.round(offsetX / indent);
  const maxDepth = previous ? previous.depth + 1 : 0;
  const minDepth = next ? next.depth : 0;
  const depth = Math.max(minDepth, Math.min(projected, maxDepth));

  if (!previous) return { depth: 0, parentId: ROOT, afterId: ROOT };
  if (depth > previous.depth) {
    return { depth, parentId: previous.id, afterId: ROOT };
  }
  if (depth === previous.depth) {
    return { depth, parentId: previous.parentId, afterId: previous.id };
  }

  // Shallower than the row above: it belongs after whichever ancestor of that
  // row sits at this depth.
  const anchor = moved
    .slice(0, overIndex)
    .reverse()
    .find((n) => n.depth === depth);

  return anchor
    ? { depth, parentId: anchor.parentId, afterId: anchor.id }
    : { depth: 0, parentId: ROOT, afterId: ROOT };
}

/**
 * The rows to write for a move, including every sibling it renumbers.
 *
 * Both sibling groups are renumbered from zero rather than nudged, so a tree
 * that was already inconsistent -- two rows sharing a rank, gaps from a
 * deletion -- comes out tidy instead of preserving the mess.
 */
export function buildMoves(
  list: Ingredient[],
  activeId: number,
  parentId: number,
  afterId: number
): BulkRow[] {
  const byId = new Map(list.map((i) => [i.id, i]));
  const active = byId.get(activeId);
  if (!active) return [];

  const from = active.parent_id || ROOT;

  const dest = childrenOf(list, parentId).filter((i) => i.id !== activeId);
  const at = afterId ? dest.findIndex((i) => i.id === afterId) + 1 : 0;
  dest.splice(at, 0, active);

  const rows = new Map<number, BulkRow>();
  const put = (id: number, patch: Omit<BulkRow, "id">) =>
    rows.set(id, { ...rows.get(id), ...patch, id });

  dest.forEach((item, index) => {
    if ((item.parent_id || ROOT) !== parentId) put(item.id, { parent_id: parentId });
    if ((item.substitute_rank ?? 0) !== index) put(item.id, { substitute_rank: index });
  });

  // The dragged row always travels, even when it happens to land on the numbers
  // it already had -- the caller uses this list to know the gesture took.
  put(activeId, {
    parent_id: parentId,
    substitute_rank: dest.findIndex((i) => i.id === activeId),
  });

  if (from !== parentId) {
    childrenOf(list, from)
      .filter((i) => i.id !== activeId)
      .forEach((item, index) => {
        if ((item.substitute_rank ?? 0) !== index) put(item.id, { substitute_rank: index });
      });
  }

  return [...rows.values()];
}

/** Apply bulk rows locally, so the tree settles under the pointer. */
export function applyMoves(list: Ingredient[], rows: BulkRow[]): Ingredient[] {
  const patch = new Map(rows.map((r) => [r.id, r]));
  return list.map((item) => {
    const row = patch.get(item.id);
    if (!row) return item;
    return {
      ...item,
      parent_id: row.parent_id ?? item.parent_id,
      substitute_rank: row.substitute_rank ?? item.substitute_rank,
      can_substitute: row.can_substitute ?? item.can_substitute,
    };
  });
}

export interface SelectGroup {
  label: string;
  options: { id: number; label: string }[];
}

/**
 * The tree as a native grouped select.
 *
 * A flat list of seventy bottles is the reason a newly added one can look like
 * it never saved: it is in there, somewhere, in a scroll of near-identical
 * names. Grouping by the top of the tree turns finding one into picking a
 * shelf and then a bottle. Nesting below that is carried by indentation, since
 * optgroup cannot nest.
 */
export function selectGroups(list: Ingredient[]): SelectGroup[] {
  const groups: SelectGroup[] = [];
  const loose: SelectGroup["options"] = [];

  for (const root of childrenOf(list, ROOT)) {
    const kids = childrenOf(list, root.id);
    if (kids.length === 0) {
      loose.push({ id: root.id, label: root.name });
      continue;
    }

    const options: SelectGroup["options"] = [];
    const walk = (node: Ingredient, depth: number) => {
      options.push({ id: node.id, label: "  ".repeat(depth) + node.name });
      for (const child of childrenOf(list, node.id)) walk(child, depth + 1);
    };
    walk(root, 0);
    groups.push({ label: root.name, options });
  }

  groups.sort((a, b) => a.label.localeCompare(b.label));
  if (loose.length > 0) {
    groups.push({
      label: "Not filed",
      options: loose.sort((a, b) => a.label.localeCompare(b.label)),
    });
  }

  return groups;
}

/**
 * Every product that may stand in for `id`, nearest and most preferred first.
 *
 * The same walk as resolvedPour, collecting instead of stopping: this is what
 * a recipe line is willing to accept, before the question of what happens to
 * be loaded.
 */
export function substitutesUnder(list: Ingredient[], id: number): Ingredient[] {
  const out: Ingredient[] = [];
  const seen = new Set<number>([id]);

  const walk = (parentId: number) => {
    for (const child of childrenOf(list, parentId)) {
      if (child.can_substitute === false || seen.has(child.id)) continue;
      seen.add(child.id);
      out.push(child);
      walk(child.id);
    }
  };

  walk(id);
  return out;
}
