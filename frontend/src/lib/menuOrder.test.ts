import { describe, it, expect } from "vitest";
import {
  flattenMenu,
  menuSections,
  moveSection,
  planMove,
  rowKey,
  sectionDrafts,
  visibleRows,
  POPULAR_ID,
  UNFILED_ID,
} from "./menuOrder";
import type { DynamicSections, MenuDrink, MenuStyle } from "./menuOrder";

const styles: MenuStyle[] = [
  { id: 1, name: "Classics", sort_order: 0, shown: true },
  { id: 2, name: "Tiki", sort_order: 1, shown: true },
];

const drinks: MenuDrink[] = [
  { id: 10, name: "Martini", style_id: 1, sort_order: 0 },
  { id: 11, name: "Negroni", style_id: 1, sort_order: 1 },
  { id: 12, name: "Mai Tai", style_id: 2, sort_order: 0 },
  { id: 13, name: "Something New", style_id: 0, sort_order: 0 },
];

/** Where they start life: Popular above every section, Other below every one,
 *  and the two worked out from the recipes between the sections and Other. */
const dynamic: DynamicSections = {
  popular: { name: "Popular", sort_order: -1, shown: true },
  unfiled: { name: "Other", sort_order: 1000, shown: true },
  virgin: { name: "Virgin", sort_order: 900, shown: true },
  handcrafted: { name: "Hand Crafted", sort_order: 901, shown: true },
};

const sections = (over: Partial<DynamicSections> = {}) =>
  menuSections(styles, { ...dynamic, ...over });

const lay = (over: Partial<DynamicSections> = {}, poured: MenuDrink[] = []) =>
  flattenMenu(sections(over), drinks, { popular: poured });

const shape = (rows: ReturnType<typeof flattenMenu>) =>
  rows.map((r) =>
    r.kind === "style"
      ? `# ${r.section.name}`
      : `${r.kind === "preview" ? "~ " : "  "}${r.drink.name}`
  );

describe("every heading the menu has", () => {
  it("merges the ones the machine works out with the ones somebody made", () => {
    expect(sections().map((s) => s.name)).toEqual([
      "Popular",
      "Classics",
      "Tiki",
      "Virgin",
      "Hand Crafted",
      "Other",
    ]);
  });

  it("puts them wherever they have been arranged, not first and last", () => {
    // The whole point: a section somebody made can sit above Popular, which is
    // how a bar gets a Featured section without anybody writing one.
    const moved = sections({ popular: { name: "Popular", sort_order: 1.5, shown: true } });
    expect(moved.map((s) => s.name)).toEqual([
      "Classics",
      "Tiki",
      "Popular",
      "Virgin",
      "Hand Crafted",
      "Other",
    ]);
  });

  it("says which of them can hold a drink", () => {
    const holds = Object.fromEntries(sections().map((s) => [s.name, s.accepts]));
    // Other accepts one because dropping there takes a drink out of a section
    // rather than putting it in one. The three worked-out headings have
    // nowhere to put anything: a drink is in Virgin because of what is in it,
    // and the way to take it out is to put gin in it.
    expect(holds).toEqual({
      Popular: false,
      Classics: true,
      Tiki: true,
      Virgin: false,
      "Hand Crafted": false,
      Other: true,
    });
  });
});

describe("laying the menu out", () => {
  it("reads section by section, in order", () => {
    expect(shape(lay())).toEqual([
      "# Popular",
      "# Classics",
      "  Martini",
      "  Negroni",
      "# Tiki",
      "  Mai Tai",
      "# Virgin",
      "# Hand Crafted",
      "# Other",
      "  Something New",
    ]);
  });

  it("shows what is in Popular without letting it be moved", () => {
    const rows = lay({}, [drinks[0], drinks[2]]);
    expect(shape(rows).slice(0, 3)).toEqual(["# Popular", "~ Martini", "~ Mai Tai"]);
    // A preview row is keyed apart from the drink's own row, which appears
    // again under its real section further down.
    expect(rows.filter((r) => r.kind === "drink" && r.drink.id === 10)).toHaveLength(1);
  });

  it("keeps every dynamic heading even with nothing under it", () => {
    // The switch and the name live on the row, so a heading that disappears on
    // a quiet machine is a setting nobody can reach.
    expect(shape(flattenMenu(sections(), []))).toEqual([
      "# Popular",
      "# Classics",
      "# Tiki",
      "# Virgin",
      "# Hand Crafted",
      "# Other",
    ]);
  });

  it("previews each worked-out heading from its own list", () => {
    // Three headings whose membership is a rule rather than a column, and the
    // arranger has to show the operator what is in each before they decide
    // where to put it.
    const rows = flattenMenu(sections(), drinks, {
      popular: [drinks[0]],
      virgin: [drinks[3]],
      handcrafted: [drinks[0], drinks[3]],
    });

    expect(shape(rows)).toEqual([
      "# Popular",
      "~ Martini",
      "# Classics",
      "  Martini",
      "  Negroni",
      "# Tiki",
      "  Mai Tai",
      "# Virgin",
      "~ Something New",
      "# Hand Crafted",
      "~ Martini",
      "~ Something New",
      "# Other",
      "  Something New",
    ]);
  });

  it("lets one drink sit under two of them at once", () => {
    // A virgin drink that is shaken is in both, and two rows may not share a
    // key -- which is why a preview key carries the heading as well.
    const rows = flattenMenu(sections(), [], {
      virgin: [drinks[3]],
      handcrafted: [drinks[3]],
    });
    const keys = rows.map((r) => r.key);

    expect(new Set(keys).size).toBe(keys.length);
  });

  it("treats a drink filed under a section that is gone as unfiled", () => {
    // Otherwise deleting a section would make its drinks vanish from a page
    // whose whole job is showing you where everything is.
    const orphan: MenuDrink = { id: 14, name: "Orphan", style_id: 99, sort_order: 0 };
    expect(shape(flattenMenu(sections(), [orphan]))).toEqual([
      "# Popular",
      "# Classics",
      "# Tiki",
      "# Virgin",
      "# Hand Crafted",
      "# Other",
      "  Orphan",
    ]);
  });

  it("counts what each section holds", () => {
    const counts = lay({}, [drinks[0]])
      .filter((r) => r.kind === "style")
      .map((r) => (r as never as { count: number }).count);
    // Popular, Classics, Tiki, Virgin, Hand Crafted, Other. The two new ones
    // hold nothing here: nothing was handed to them to preview.
    expect(counts).toEqual([1, 2, 1, 0, 0, 1]);
  });
});

describe("dropping a drink", () => {
  const rows = lay({}, [drinks[0]]);

  it("takes the section of the heading it landed under", () => {
    // Mai Tai dropped onto Negroni's row: it joins Classics.
    const { writes } = planMove(rows, rowKey("drink", 12), rowKey("drink", 11));
    expect(writes).toContainEqual({ id: 12, style_id: 1, sort_order: 1 });
  });

  it("renumbers what it landed among", () => {
    const { rows: after } = planMove(rows, rowKey("drink", 12), rowKey("drink", 10));
    expect(shape(after)).toEqual([
      "# Popular",
      "~ Martini",
      "# Classics",
      "  Mai Tai",
      "  Martini",
      "  Negroni",
      "# Tiki",
      "# Virgin",
      "# Hand Crafted",
      "# Other",
      "  Something New",
    ]);
  });

  it("can be dragged onto a heading to join that section", () => {
    const { writes } = planMove(rows, rowKey("drink", 13), rowKey("style", 2));
    expect(writes).toContainEqual({ id: 13, style_id: 2, sort_order: 0 });
  });

  it("can be dragged onto Other to come out of its section", () => {
    // Which is the only gesture for unfiling, and the reason Other accepts a
    // drop at all.
    const { writes } = planMove(rows, rowKey("drink", 10), rowKey("style", UNFILED_ID));
    expect(writes).toContainEqual({ id: 10, style_id: UNFILED_ID, sort_order: 0 });
  });

  it("cannot be dropped on Popular, and nothing happens when it is tried", () => {
    // Not quietly filed somewhere else: there is no way to write down "this
    // one is popular", so the gesture means nothing and does nothing.
    const attempt = planMove(rows, rowKey("drink", 12), rowKey("style", POPULAR_ID));
    expect(attempt.writes).toEqual([]);
    expect(attempt.rows).toBe(rows);
  });

  it("cannot be dropped in among Popular's drinks either", () => {
    const attempt = planMove(rows, rowKey("drink", 12), rowKey("preview", 10));
    expect(attempt.writes).toEqual([]);
  });

  it("cannot land above the first section that can hold one", () => {
    // Popular is the first heading here, and a drink cannot belong to it.
    const attempt = planMove(rows, rowKey("drink", 12), rowKey("style", POPULAR_ID));
    expect(attempt.writes).toEqual([]);
  });

  it("joins the first section when dropped on its heading", () => {
    // Rather than landing above it, where there is no section at all.
    const { writes } = planMove(rows, rowKey("drink", 12), rowKey("style", 1));
    expect(writes).toContainEqual({ id: 12, style_id: 1, sort_order: 0 });
  });

  it("writes only what actually changed", () => {
    // Dropping a drink back where it already was is not four writes.
    const { writes } = planMove(rows, rowKey("drink", 10), rowKey("drink", 10));
    expect(writes).toEqual([]);
  });

  it("ignores a drag of a heading, which moves by its own control", () => {
    expect(planMove(rows, rowKey("style", 1), rowKey("drink", 12)).writes).toEqual([]);
  });

  it("ignores a drag of a Popular row, which is only there to be read", () => {
    expect(planMove(rows, rowKey("preview", 10), rowKey("drink", 12)).writes).toEqual([]);
  });

  it("ignores a drop on a row that is no longer there", () => {
    expect(planMove(rows, rowKey("drink", 10), "drink:999").writes).toEqual([]);
  });
});

describe("folding a section up", () => {
  const rows = lay({}, [drinks[0]]);

  it("hides the drinks under it and nothing else", () => {
    expect(shape(visibleRows(rows, new Set([1])))).toEqual([
      "# Popular",
      "~ Martini",
      "# Classics",
      "# Tiki",
      "  Mai Tai",
      "# Virgin",
      "# Hand Crafted",
      "# Other",
      "  Something New",
    ]);
  });

  it("puts Popular's drinks away too", () => {
    expect(shape(visibleRows(rows, new Set([POPULAR_ID])))).not.toContain("~ Martini");
  });

  it("can put every drink away and leave the running order", () => {
    // Which is the point of folding: a dozen headings buried in eighty drinks.
    const only = visibleRows(rows, new Set([POPULAR_ID, 1, 2, UNFILED_ID]));
    expect(shape(only)).toEqual([
      "# Popular",
      "# Classics",
      "# Tiki",
      "# Virgin",
      "# Hand Crafted",
      "# Other",
    ]);
  });

  it("keeps what is hidden in the arithmetic", () => {
    // The trap: a drop into a folded section renumbers the drinks inside it,
    // so the move is planned against the whole menu and not against what
    // happens to be on screen. Planned on the visible rows instead, Mai Tai
    // would take position 0 and the two it cannot see would go on claiming 0
    // and 1 -- an order that looks right until somebody unfolds it.
    const { writes } = planMove(rows, rowKey("drink", 12), rowKey("style", 1));
    expect(writes).toEqual([
      { id: 12, style_id: 1, sort_order: 0 },
      { id: 10, style_id: 1, sort_order: 1 },
      { id: 11, style_id: 1, sort_order: 2 },
    ]);
  });
});

describe("dropping onto a worked-out heading", () => {
  it("is refused, because there is nothing to write down", () => {
    // A drink is in Virgin because of what is in it. The way to take it out is
    // to put gin in it, not to drag it somewhere else.
    const rows = flattenMenu(sections(), drinks, { virgin: [drinks[3]] });
    const virgin = rows.find((r) => r.kind === "style" && r.section.dynamic === "virgin")!;

    const { writes } = planMove(rows, rowKey("drink", 12), virgin.key);

    expect(writes).toEqual([]);
  });
});

describe("moving a section", () => {
  it("swaps it with its neighbour and renumbers from zero", () => {
    const moved = moveSection(sections(), 2, -1);
    expect(moved.map((s) => [s.name, s.sort_order])).toEqual([
      ["Popular", 0],
      ["Tiki", 1],
      ["Classics", 2],
      ["Virgin", 3],
      ["Hand Crafted", 4],
      ["Other", 5],
    ]);
  });

  it("moves the dynamic headings like any other", () => {
    // Popular below Classics is the arrangement the Featured plan rests on.
    expect(moveSection(sections(), POPULAR_ID, 1).map((s) => s.name)).toEqual([
      "Classics",
      "Popular",
      "Tiki",
      "Virgin",
      "Hand Crafted",
      "Other",
    ]);
  });

  it("does nothing at the ends", () => {
    const asArranged = ["Popular", "Classics", "Tiki", "Virgin", "Hand Crafted", "Other"];
    expect(moveSection(sections(), POPULAR_ID, -1).map((s) => s.name)).toEqual(asArranged);
    expect(moveSection(sections(), UNFILED_ID, 1).map((s) => s.name)).toEqual(asArranged);
  });
});

describe("what gets saved", () => {
  it("sends the whole list, with the dynamic rows named by kind", () => {
    expect(sectionDrafts(sections())).toEqual([
      { id: 0, name: "Popular", sort_order: -1, dynamic: "popular", shown: true },
      { id: 1, name: "Classics", sort_order: 0, dynamic: "", shown: true },
      { id: 2, name: "Tiki", sort_order: 1, dynamic: "", shown: true },
      { id: 0, name: "Virgin", sort_order: 900, dynamic: "virgin", shown: true },
      { id: 0, name: "Hand Crafted", sort_order: 901, dynamic: "handcrafted", shown: true },
      { id: 0, name: "Other", sort_order: 1000, dynamic: "unfiled", shown: true },
    ]);
  });

  it("carries whether each is on the menu, both kinds the same way", () => {
    // The one field that has to travel for either kind, though they land a
    // layer apart: a column for a section somebody made, a setting for one the
    // machine works out. The screen says `shown` and the endpoint files it.
    const hidden = menuSections([{ id: 1, name: "Tiki", sort_order: 0, shown: false }], {
      ...dynamic,
      popular: { name: "Popular", sort_order: -1, shown: false },
    });
    const drafts = sectionDrafts(hidden);
    expect(drafts.find((d) => d.name === "Tiki")!.shown).toBe(false);
    expect(drafts.find((d) => d.dynamic === "popular")!.shown).toBe(false);
    expect(drafts.find((d) => d.dynamic === "unfiled")!.shown).toBe(true);
  });

  it("carries no row id for a section that has no row", () => {
    // POPULAR_ID and UNFILED_ID address the headings on screen; neither is a
    // drink_style the server could write to.
    const drafts = sectionDrafts(sections());
    expect(drafts.every((d) => d.id >= 0)).toBe(true);
  });
});
