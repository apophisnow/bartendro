import { describe, it, expect } from "vitest";
import { flattenMenu, planMove, reorderStyles, rowKey, UNFILED_ID } from "./menuOrder";
import type { MenuDrink, MenuStyle } from "./menuOrder";

const styles: MenuStyle[] = [
  { id: 1, name: "Classics", sort_order: 0 },
  { id: 2, name: "Tiki", sort_order: 1 },
];

const drinks: MenuDrink[] = [
  { id: 10, name: "Martini", style_id: 1, sort_order: 0 },
  { id: 11, name: "Negroni", style_id: 1, sort_order: 1 },
  { id: 12, name: "Mai Tai", style_id: 2, sort_order: 0 },
  { id: 13, name: "Something New", style_id: 0, sort_order: 0 },
];

const shape = (rows: ReturnType<typeof flattenMenu>) =>
  rows.map((r) => (r.kind === "style" ? `# ${r.style.name}` : `  ${r.drink.name}`));

describe("laying the menu out", () => {
  it("reads section by section, in order", () => {
    expect(shape(flattenMenu(styles, drinks))).toEqual([
      "# Classics",
      "  Martini",
      "  Negroni",
      "# Tiki",
      "  Mai Tai",
      "# Unfiled",
      "  Something New",
    ]);
  });

  it("gives unfiled drinks a heading of their own, at the end", () => {
    const rows = flattenMenu(styles, drinks);
    expect(rows[rows.length - 2]).toMatchObject({ kind: "style" });
    expect(rows[rows.length - 1]).toMatchObject({ kind: "drink" });
  });

  it("treats a drink filed under a section that is gone as unfiled", () => {
    // Otherwise deleting a section would make its drinks vanish from a page
    // whose whole job is showing you where everything is.
    const orphan: MenuDrink = { id: 14, name: "Orphan", style_id: 99, sort_order: 0 };
    expect(shape(flattenMenu(styles, [orphan]))).toEqual([
      "# Classics",
      "# Tiki",
      "# Unfiled",
      "  Orphan",
    ]);
  });

  it("counts what each section holds", () => {
    const rows = flattenMenu(styles, drinks);
    const counts = rows
      .filter((r) => r.kind === "style")
      .map((r) => (r as never as { count: number }).count);
    expect(counts).toEqual([2, 1, 1]);
  });
});

describe("dropping a drink", () => {
  const rows = flattenMenu(styles, drinks);

  it("takes the section of the heading it landed under", () => {
    // Mai Tai dropped onto Negroni's row: it joins Classics.
    const { writes } = planMove(rows, rowKey("drink", 12), rowKey("drink", 11));
    expect(writes).toContainEqual({ id: 12, style_id: 1, sort_order: 1 });
  });

  it("renumbers what it landed among", () => {
    const { rows: after } = planMove(rows, rowKey("drink", 12), rowKey("drink", 10));
    expect(shape(after)).toEqual([
      "# Classics",
      "  Mai Tai",
      "  Martini",
      "  Negroni",
      "# Tiki",
      "# Unfiled",
      "  Something New",
    ]);
  });

  it("can be dragged onto a heading to join that section", () => {
    const { writes } = planMove(rows, rowKey("drink", 13), rowKey("style", 2));
    expect(writes).toContainEqual({ id: 13, style_id: 2, sort_order: 0 });
  });

  it("can be dragged out of every section", () => {
    const { writes } = planMove(rows, rowKey("drink", 10), rowKey("style", UNFILED_ID));
    expect(writes).toContainEqual({ id: 10, style_id: UNFILED_ID, sort_order: 0 });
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

  it("ignores a drop on a row that is no longer there", () => {
    expect(planMove(rows, rowKey("drink", 10), "drink:999").writes).toEqual([]);
  });
});

describe("moving a section", () => {
  it("swaps it with its neighbour and renumbers from zero", () => {
    expect(reorderStyles(styles, 2, -1).map((s) => [s.name, s.sort_order])).toEqual([
      ["Tiki", 0],
      ["Classics", 1],
    ]);
  });

  it("does nothing at the ends", () => {
    expect(reorderStyles(styles, 1, -1).map((s) => s.name)).toEqual(["Classics", "Tiki"]);
    expect(reorderStyles(styles, 2, 1).map((s) => s.name)).toEqual(["Classics", "Tiki"]);
  });
});
