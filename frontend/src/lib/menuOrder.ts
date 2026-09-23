import { arrayMove } from "@dnd-kit/sortable";

/**
 * Arranging a menu: which section a drink sits in, and in what order.
 *
 * One level, so there is no depth to work out from how far right something was
 * dragged -- a drink belongs to whichever section heading it landed under, and
 * that is the whole rule. The headings sit in the same list as the drinks so
 * dropping between two sections has somewhere to land.
 *
 * Two of the headings are not sections anybody made. Popular is whatever has
 * been poured most lately and Other is whatever nobody filed, so neither has a
 * row and neither has members to store -- but both are headings on the menu,
 * so both take their place in the one running order the operator arranges.
 * What separates them here is `accepts`: whether a drink dropped on a heading
 * lands somewhere that can be written down.
 */

/** The section for drinks belonging to none. Its drinks are stored `style_id: 0`. */
export const UNFILED_ID = 0;

/**
 * Popular, which is never a row and never a place a drink is stored.
 *
 * Negative so it cannot collide with a section the operator made, and so a
 * write carrying it is obviously wrong rather than subtly wrong -- the server
 * refuses an unknown style id, which is what it would look like.
 */
export const POPULAR_ID = -1;
/** Every recipe with no alcohol in it. Negative for the same reason. */
export const VIRGIN_ID = -2;
/** Every recipe with a written step in its method. */
export const HANDCRAFTED_ID = -3;

/** "" for a section somebody made, otherwise which one the menu works out. */
export type DynamicKind = "" | "popular" | "unfiled" | "virgin" | "handcrafted";

/**
 * The headings whose membership is worked out rather than stored.
 *
 * Nothing can be dropped on one of these and nothing can be dragged out: a
 * drink is in Virgin because of what it is made of, and the way to take it
 * out is to put gin in it. Unfiled is the exception and is not here -- a drop
 * there means "take this out of its section", which is a real thing to write
 * down.
 */
export const COMPUTED: DynamicKind[] = ["popular", "virgin", "handcrafted"];

/** A section the operator made: a drink_style row. */
export interface MenuStyle {
  id: number;
  name: string;
  sort_order: number;
  shown: boolean;
}

export interface MenuDrink {
  id: number;
  name: string;
  style_id: number;
  sort_order: number;
}

/** Any heading on the menu, made by the operator or worked out by the machine. */
export interface MenuSection {
  id: number;
  name: string;
  sort_order: number;
  dynamic: DynamicKind;
  /** Whether a drink dropped here lands somewhere that can be stored. */
  accepts: boolean;
  /**
   * Whether the menu draws it.
   *
   * One field for both kinds, though they are stored a layer apart -- a
   * column for a section somebody made, a setting for one the machine works
   * out. The arranger used to ask that question two ways and could only
   * answer it for the second, which is why a section somebody made could not
   * be hidden at all.
   */
  shown: boolean;
}

/**
 * The headings the machine works out, as the display options hold them.
 *
 * A name, a place and whether the menu draws it -- three settings each, where
 * a section somebody made has three columns. That symmetry is what lets one
 * list carry both kinds and one control answer for either.
 */
interface DynamicSection {
  name: string;
  sort_order: number;
  shown: boolean;
}

export interface DynamicSections {
  popular: DynamicSection;
  unfiled: DynamicSection;
  virgin: DynamicSection;
  handcrafted: DynamicSection;
}

/** A section as `POST /ws/styles/save` takes it. `id: 0` with no kind creates. */
export interface SectionDraft {
  id: number;
  name: string;
  sort_order: number;
  dynamic: DynamicKind;
  shown: boolean;
}

export type MenuRow =
  | { kind: "style"; key: string; section: MenuSection; count: number }
  | { kind: "drink"; key: string; drink: MenuDrink; styleId: number }
  /** A drink under Popular: shown to say what is in there, and not movable. */
  | { kind: "preview"; key: string; drink: MenuDrink };

/** Namespaced, because a style and a drink can share a number. */
export const rowKey = (kind: "style" | "drink" | "preview", id: number) => `${kind}:${id}`;

/** The row key of a heading, which is how the arranger addresses one. */
export const sectionKey = (section: MenuSection) => rowKey("style", section.id);

function byPosition(a: MenuDrink, b: MenuDrink): number {
  const order = (a.sort_order ?? 0) - (b.sort_order ?? 0);
  if (order !== 0) return order;
  return a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
}

/** Sections in the order the menu shows them, by position then by name. */
function byRank(a: MenuSection, b: MenuSection): number {
  const rank = (a.sort_order ?? 0) - (b.sort_order ?? 0);
  if (rank !== 0) return rank;
  return a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
}

/**
 * Every heading the menu has, in one order.
 *
 * The two dynamic ones are merged in by their stored positions rather than
 * pinned first and last, which is what lets a section somebody made sit above
 * Popular -- and is the whole reason a bar can have a Featured section without
 * anybody writing code for one.
 */
export function menuSections(styles: MenuStyle[], dynamic: DynamicSections): MenuSection[] {
  const stored: MenuSection[] = styles.map((style) => ({
    id: style.id,
    name: style.name,
    sort_order: style.sort_order ?? 0,
    dynamic: "",
    accepts: true,
    shown: style.shown,
  }));

  const all: MenuSection[] = [
    ...stored,
    {
      id: POPULAR_ID,
      name: dynamic.popular.name,
      sort_order: dynamic.popular.sort_order ?? 0,
      shown: dynamic.popular.shown,
      dynamic: "popular",
      // Nothing can be dropped here: its members are whatever has been poured,
      // and there is no way to write "put this one in" down.
      accepts: false,
    },
    {
      id: VIRGIN_ID,
      name: dynamic.virgin.name,
      sort_order: dynamic.virgin.sort_order ?? 0,
      shown: dynamic.virgin.shown,
      dynamic: "virgin",
      // Worked out from the recipe, so there is nothing to drop in: a drink
      // is here because of what is in it.
      accepts: false,
    },
    {
      id: HANDCRAFTED_ID,
      name: dynamic.handcrafted.name,
      sort_order: dynamic.handcrafted.sort_order ?? 0,
      shown: dynamic.handcrafted.shown,
      dynamic: "handcrafted",
      accepts: false,
    },
    {
      id: UNFILED_ID,
      name: dynamic.unfiled.name,
      sort_order: dynamic.unfiled.sort_order ?? 0,
      shown: dynamic.unfiled.shown,
      dynamic: "unfiled",
      // This one does accept a drop, because dropping here takes a drink out
      // of its section rather than putting it in one -- and "in no section" is
      // a real thing to store. It is also the only gesture for unfiling.
      accepts: true,
    },
  ];
  return all.sort(byRank);
}

/**
 * The flat list the arranger drags in: a heading, its drinks, the next heading.
 *
 * Both dynamic headings are always emitted, even with nothing under them,
 * because the switch and the name live on the row. A Popular heading that
 * vanishes on a quiet machine is a setting the operator cannot reach. The
 * customer menu does the opposite and drops an empty section, which is the
 * right answer there and the wrong one here.
 */
export function flattenMenu(
  sections: MenuSection[],
  drinks: MenuDrink[],
  previews: Partial<Record<DynamicKind, MenuDrink[]>> = {}
): MenuRow[] {
  const ordered = [...sections].sort(byRank);
  // Only sections somebody made can hold a drink's `style_id`, so a drink
  // pointing at a section that has since gone falls into the unfiled one.
  const known = new Set(ordered.filter((s) => s.dynamic === "").map((s) => s.id));

  const rows: MenuRow[] = [];
  for (const section of ordered) {
    if (COMPUTED.includes(section.dynamic)) {
      const shown = previews[section.dynamic] ?? [];
      rows.push({ kind: "style", key: sectionKey(section), section, count: shown.length });
      for (const drink of shown) {
        // Namespaced by the heading as well as the drink: one drink can sit
        // under two of these at once -- a virgin drink that is shaken is in
        // both -- and two rows may not share a key.
        rows.push({
          kind: "preview",
          key: `${section.dynamic}:${rowKey("preview", drink.id)}`,
          drink,
        });
      }
      continue;
    }

    const mine = drinks
      .filter((d) =>
        section.id === UNFILED_ID
          ? !d.style_id || !known.has(d.style_id)
          : d.style_id === section.id
      )
      .sort(byPosition);
    rows.push({ kind: "style", key: sectionKey(section), section, count: mine.length });
    for (const drink of mine) {
      rows.push({ kind: "drink", key: rowKey("drink", drink.id), drink, styleId: section.id });
    }
  }
  return rows;
}

/**
 * The rows to draw with some sections folded up.
 *
 * Only ever for the screen. Everything that works out where a drink goes runs
 * on the whole list, because a drop into a folded section still renumbers the
 * drinks inside it -- run the arithmetic on what happens to be visible and the
 * dropped drink takes position 0 while the hidden ones go on claiming theirs,
 * which looks perfectly right until somebody unfolds it.
 *
 * Each row already says which section it belongs to, so this asks rather than
 * carrying a flag down the list.
 */
export function visibleRows(rows: MenuRow[], collapsed: ReadonlySet<number>): MenuRow[] {
  return rows.filter((row) =>
    row.kind === "style" ? true : !collapsed.has(row.kind === "drink" ? row.styleId : POPULAR_ID)
  );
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
 *
 * A drop that would put a drink somewhere unstorable changes nothing at all --
 * no rows, no writes -- rather than being quietly put somewhere else. The only
 * such place is Popular, and a drink cannot be "in" Popular by any means.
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

  const target = rows[to];
  if (target.kind === "style" && !target.section.accepts) {
    return { rows, writes: [] };
  }

  // Dropping onto a heading means joining that section, so the drink goes just
  // below it. Plain arrayMove would put it above -- into the section before,
  // which is the opposite of what the gesture says. Only when travelling
  // upwards: coming from below, removing the row already shifts the heading
  // past it.
  const at = target.kind === "style" && from > to ? to + 1 : to;
  const moved = arrayMove(rows, from, at);

  // A drink cannot come before the first heading that can hold one; there
  // would be no section to put it in. Popular can now be that first heading,
  // which is why this asks about accepting rather than about being a heading.
  const firstHolder = moved.findIndex((r) => r.kind === "style" && r.section.accepts);
  if (moved.findIndex((r) => r.key === activeKey) < firstHolder) {
    return { rows, writes: [] };
  }

  const writes: ArrangeRow[] = [];
  const next: MenuRow[] = [];
  let styleId = UNFILED_ID;
  let holds = true;
  let position = 0;

  for (const row of moved) {
    if (row.kind === "style") {
      styleId = row.section.id;
      holds = row.section.accepts;
      position = 0;
      next.push(row);
      continue;
    }
    if (row.kind === "preview") {
      next.push(row);
      continue;
    }
    // Belt and braces for a keyboard drag, or for a third dynamic section
    // added later: a drink under a heading that cannot hold one means the
    // move was never legal, so none of it happens.
    if (!holds) {
      return { rows, writes: [] };
    }
    const drink = { ...row.drink, style_id: styleId, sort_order: position };
    if (row.drink.style_id !== styleId || row.drink.sort_order !== position) {
      writes.push({ id: drink.id, style_id: styleId, sort_order: position });
    }
    next.push({ ...row, drink, styleId });
    position += 1;
  }

  // Counts move with the drinks. A computed heading keeps its own, since
  // nothing was dropped into it and nothing came out.
  const counted = next.map((row) =>
    row.kind === "style" && !COMPUTED.includes(row.section.dynamic)
      ? {
          ...row,
          count: next.filter((r) => r.kind === "drink" && r.styleId === row.section.id).length,
        }
      : row
  );

  return { rows: counted, writes };
}

/**
 * Sections in a new order, renumbered from zero and ready to save.
 *
 * The dynamic two move with the rest, which is the point: they are headings on
 * the same menu. Renumbering densely is also what retires the wide defaults
 * they start life with.
 */
export function moveSection(sections: MenuSection[], id: number, delta: number): MenuSection[] {
  const sorted = [...sections].sort(byRank);
  const at = sorted.findIndex((s) => s.id === id);
  const to = at + delta;
  if (at === -1 || to < 0 || to >= sorted.length) return sorted;
  return arrayMove(sorted, at, to).map((s, i) => ({ ...s, sort_order: i }));
}

/**
 * The whole section list as the save endpoint takes it.
 *
 * All of it travels, dynamic rows included, because one gesture renumbers
 * everything it passed and the two kinds are stored in different places -- a
 * row's position is a column, a dynamic one's is a setting. Sending them
 * separately walks the menu through orders nobody asked for.
 */
export function sectionDrafts(sections: MenuSection[]): SectionDraft[] {
  return [...sections].sort(byRank).map((s) => ({
    // A dynamic section has no row, so it carries no id: the kind says which
    // pair of settings it is.
    id: s.dynamic === "" ? s.id : 0,
    name: s.name,
    sort_order: s.sort_order,
    dynamic: s.dynamic,
    shown: s.shown,
  }));
}
