import { arrayMove } from "@dnd-kit/sortable";

/**
 * Arranging a menu: which section a drink sits in, and in what order.
 *
 * One level, so there is no depth to work out from how far right something was
 * dragged -- a drink belongs to whichever section heading it landed under, and
 * that is the whole rule. The headings sit in the same list as the drinks so
 * dropping between two sections has somewhere to land.
 */

/** The section for drinks belonging to none. Always last, never stored. */
export const UNFILED_ID = 0;

export interface MenuStyle {
  id: number;
  name: string;
  sort_order: number;
}

export interface MenuDrink {
  id: number;
  name: string;
  style_id: number;
  sort_order: number;
}

export type MenuRow =
  | { kind: "style"; key: string; style: MenuStyle; count: number }
  | { kind: "drink"; key: string; drink: MenuDrink; styleId: number };

/** Namespaced, because a style and a drink can share a number. */
export const rowKey = (kind: "style" | "drink", id: number) => `${kind}:${id}`;

function byPosition(a: MenuDrink, b: MenuDrink): number {
  const order = (a.sort_order ?? 0) - (b.sort_order ?? 0);
  if (order !== 0) return order;
  return a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
}

export function flattenMenu(styles: MenuStyle[], drinks: MenuDrink[]): MenuRow[] {
  const sections = [...styles].sort(
    (a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0) || a.name.localeCompare(b.name)
  );
  // Unfiled is a real place a drink can be, so it gets a heading like the
  // others -- otherwise there is nowhere to drag something you want out of a
  // section, and no way to see what is not on the menu yet.
  const known = new Set(sections.map((s) => s.id));
  const all = [
    ...sections,
    { id: UNFILED_ID, name: "Unfiled", sort_order: Number.MAX_SAFE_INTEGER },
  ];

  const rows: MenuRow[] = [];
  for (const style of all) {
    const mine = drinks
      .filter((d) =>
        style.id === UNFILED_ID ? !d.style_id || !known.has(d.style_id) : d.style_id === style.id
      )
      .sort(byPosition);
    rows.push({ kind: "style", key: rowKey("style", style.id), style, count: mine.length });
    for (const drink of mine) {
      rows.push({ kind: "drink", key: rowKey("drink", drink.id), drink, styleId: style.id });
    }
  }
  return rows;
}

export interface ArrangeRow {
  id: number;
  style_id: number;
  sort_order: number;
}

/**
 * The rows after a drink is dropped, and the writes that follow.
 *
 * A drink takes the section of the nearest heading above where it landed. Both
 * the group it left and the group it joined are renumbered from zero, so a
 * menu that was already inconsistent comes out tidy rather than keeping the
 * mess.
 */
export function planMove(
  rows: MenuRow[],
  activeKey: string,
  overKey: string
): { rows: MenuRow[]; writes: ArrangeRow[] } {
  const from = rows.findIndex((r) => r.key === activeKey);
  const to = rows.findIndex((r) => r.key === overKey);
  if (from === -1 || to === -1 || rows[from].kind !== "drink") {
    return { rows, writes: [] };
  }

  // Dropping onto a heading means joining that section, so the drink goes just
  // below it. Plain arrayMove would put it above -- into the section before,
  // which is the opposite of what the gesture says. Only when travelling
  // upwards: coming from below, removing the row already shifts the heading
  // past it.
  const target = rows[to].kind === "style" && from > to ? to + 1 : to;
  const moved = arrayMove(rows, from, target);

  // A drink cannot come before the first heading; there would be no section to
  // put it in.
  const firstHeading = moved.findIndex((r) => r.kind === "style");
  if (moved.findIndex((r) => r.key === activeKey) < firstHeading) {
    return { rows, writes: [] };
  }

  const writes: ArrangeRow[] = [];
  const next: MenuRow[] = [];
  let styleId = UNFILED_ID;
  let position = 0;

  for (const row of moved) {
    if (row.kind === "style") {
      styleId = row.style.id;
      position = 0;
      next.push(row);
      continue;
    }
    const drink = { ...row.drink, style_id: styleId, sort_order: position };
    if (row.drink.style_id !== styleId || row.drink.sort_order !== position) {
      writes.push({ id: drink.id, style_id: styleId, sort_order: position });
    }
    next.push({ ...row, drink, styleId });
    position += 1;
  }

  // Counts move with the drinks.
  const counted = next.map((row) =>
    row.kind === "style"
      ? {
          ...row,
          count: next.filter((r) => r.kind === "drink" && r.styleId === row.style.id).length,
        }
      : row
  );

  return { rows: counted, writes };
}

/** Sections in a new order, renumbered from zero and ready to save. */
export function reorderStyles(styles: MenuStyle[], id: number, delta: number): MenuStyle[] {
  const sorted = [...styles].sort((a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0));
  const at = sorted.findIndex((s) => s.id === id);
  const to = at + delta;
  if (at === -1 || to < 0 || to >= sorted.length) return sorted;
  return arrayMove(sorted, at, to).map((s, i) => ({ ...s, sort_order: i }));
}
