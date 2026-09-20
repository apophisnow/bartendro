import { describe, it, expect } from "vitest";
import {
  applyMoves,
  buildMoves,
  childOf,
  childrenOf,
  descendantIds,
  flatten,
  matching,
  pathOf,
  project,
  reparentOrphans,
  resolvedPour,
  selectGroups,
  substitutesUnder,
  INDENT,
} from "./ingredientTree";
import type { Ingredient } from "@/types";

const ing = (id: number, name: string, parent = 0, rest: Partial<Ingredient> = {}): Ingredient => ({
  id,
  name,
  short_name: name,
  name_pattern: name,
  brand: "",
  desc: "",
  bottle_ml: 0,
  bottle_cost: 0,
  bottle_priced_at: 0,
  cost_per_ml: 0,
  priced: false,
  abv: 40,
  character: 1,
  type: 1,
  external: false,
  image_light: "",
  image_dark: "",
  parent_id: parent,
  substitute_rank: 0,
  can_substitute: true,
  exclude_from_shots: false,
  components: [],
  ...rest,
});

/**
 * The two shapes the whole design turns on.
 *
 * Whiskey holds bourbons and a rye, so a recipe asking for whiskey reaches any
 * of them. Vodka holds plain vodkas and a citrus vodka, and the citrus branch
 * is cut: it is still a vodka, but a recipe asking for plain vodka did not ask
 * for the flavour.
 */
const TREE: Ingredient[] = [
  ing(1, "Whiskey", 0),
  ing(2, "Bourbon", 1),
  ing(3, "Eagle Rare", 2, { substitute_rank: 1 }),
  ing(4, "Buffalo Trace", 2, { substitute_rank: 0 }),
  ing(5, "Rye", 1),
  ing(10, "Vodka", 0),
  ing(11, "Tito's", 10),
  ing(12, "Citrus Vodka", 10, { can_substitute: false }),
  ing(13, "Absolut Citron", 12),
];

const names = (items: Ingredient[]) => items.map((i) => i.name);

describe("what gets poured", () => {
  it("pours the exact thing when it is loaded", () => {
    expect(resolvedPour(TREE, 2, new Set([2, 3]))?.name).toBe("Bourbon");
  });

  it("reaches down to whichever bottle is loaded", () => {
    expect(resolvedPour(TREE, 2, new Set([3]))?.name).toBe("Eagle Rare");
  });

  it("reaches through an intermediate category", () => {
    // Nobody filed Eagle Rare under Whiskey by hand; it is found via Bourbon.
    expect(resolvedPour(TREE, 1, new Set([3]))?.name).toBe("Eagle Rare");
  });

  it("prefers the lower rank among siblings", () => {
    expect(resolvedPour(TREE, 2, new Set([3, 4]))?.name).toBe("Buffalo Trace");
  });

  it("will not pour a citrus vodka for a plain vodka", () => {
    expect(resolvedPour(TREE, 10, new Set([13]))).toBeNull();
  });

  it("still pours it when the recipe asks for citrus vodka", () => {
    expect(resolvedPour(TREE, 12, new Set([13]))?.name).toBe("Absolut Citron");
  });

  it("takes a plain vodka when one is loaded", () => {
    expect(resolvedPour(TREE, 10, new Set([11, 13]))?.name).toBe("Tito's");
  });

  it("says nothing rather than guessing when the shelf is bare", () => {
    expect(resolvedPour(TREE, 1, new Set())).toBeNull();
  });
});

describe("what a recipe line will accept", () => {
  it("offers everything below, nearest and most preferred first", () => {
    expect(names(substitutesUnder(TREE, 1))).toEqual([
      "Bourbon",
      "Buffalo Trace",
      "Eagle Rare",
      "Rye",
    ]);
  });

  it("drops a cut branch wholesale, not just the row that was cut", () => {
    expect(names(substitutesUnder(TREE, 10))).toEqual(["Tito's"]);
  });
});

describe("reading the tree", () => {
  it("names the ancestors", () => {
    expect(names(pathOf(TREE, 3))).toEqual(["Whiskey", "Bourbon"]);
  });

  it("finds everything underneath", () => {
    expect([...descendantIds(TREE, 1)].sort((a, b) => a - b)).toEqual([2, 3, 4, 5]);
  });

  it("sorts tied siblings by name, so an unranked tree still reads alphabetically", () => {
    expect(names(childrenOf(TREE, 10))).toEqual(["Citrus Vodka", "Tito's"]);
  });

  it("brings a row with a dangling parent back to the top rather than losing it", () => {
    expect(reparentOrphans([ing(9, "Orphan", 999)])[0].parent_id).toBe(0);
  });

  it("keeps collapsed branches shut", () => {
    expect(names(flatten(TREE, new Set([1])).map((n) => n.item))).toEqual([
      "Vodka",
      "Citrus Vodka",
      "Absolut Citron",
      "Tito's",
      "Whiskey",
    ]);
  });

  it("keeps the ancestors of a match visible", () => {
    const hits = matching(TREE, "citron");
    expect([...hits].sort((a, b) => a - b)).toEqual([10, 12, 13]);
  });

  it("groups the picker by shelf, with loose bottles last", () => {
    const groups = selectGroups([...TREE, ing(20, "Campari")]);
    expect(groups.map((g) => g.label)).toEqual(["Vodka", "Whiskey", "Not filed"]);
  });
});

describe("dragging a row", () => {
  const flat = flatten(TREE, new Set());

  it("lays the tree out depth first", () => {
    expect(flat.map((n) => `${n.depth}${n.item.name}`)).toEqual([
      "0Vodka",
      "1Citrus Vodka",
      "2Absolut Citron",
      "1Tito's",
      "0Whiskey",
      "1Bourbon",
      "2Buffalo Trace",
      "2Eagle Rare",
      "1Rye",
    ]);
  });

  it("files under the row above when pulled one notch right", () => {
    // Rye dropped on Eagle Rare's line, pulled right: it joins the bourbons.
    const to = project(flat, 5, 3, INDENT, INDENT);
    expect([to.parentId, to.afterId]).toEqual([2, 4]);
  });

  it("reorders siblings when pulled straight up", () => {
    // Tito's above Citrus Vodka: still under Vodka, now first among them.
    const to = project(flat, 11, 12, 0, INDENT);
    expect([to.parentId, to.afterId]).toEqual([10, 0]);
  });

  it("cannot be pulled deeper than its neighbours allow", () => {
    // Ten notches right of a row whose neighbour sits at depth 1.
    const to = project(flat, 11, 12, INDENT * 10, INDENT);
    expect(to.depth).toBe(1);
  });

  it("ignores a drop on a row that is no longer there", () => {
    expect(project(flat, 5, 999, 0, INDENT)).toEqual({ depth: 0, parentId: 0, afterId: 0 });
  });
});

describe("the writes a move produces", () => {
  it("carries the renumbered siblings with it", () => {
    // Eagle Rare out to the top level, landing after Vodka.
    const rows = buildMoves(TREE, 3, 0, 10);
    expect(
      rows.map((r) => `${r.id}:${r.parent_id ?? "-"}:${r.substitute_rank ?? "-"}`).sort()
    ).toEqual(["1:-:2", "3:0:1"]);
  });

  it("leaves the tree consistent once applied", () => {
    const after = applyMoves(TREE, buildMoves(TREE, 3, 0, 10));
    expect(names(childrenOf(after, 2))).toEqual(["Buffalo Trace"]);
    expect(resolvedPour(after, 1, new Set([3]))).toBeNull();
  });

  it("files under a bottle as readily as under a category", () => {
    // A node is a node. Putting a rye inside Tito's is a mistake, but an
    // ordinary one, as visible and as undoable as any other misplaced row.
    const rows = buildMoves(TREE, 5, 11, 0);
    expect(rows.find((r) => r.id === 5)).toMatchObject({ parent_id: 11, substitute_rank: 0 });
  });

  it("writes the dragged row even when its numbers happen not to change", () => {
    const rows = buildMoves(TREE, 4, 2, 0);
    expect(rows.some((r) => r.id === 4)).toBe(true);
  });

  it("refuses to move something that is not there", () => {
    expect(buildMoves(TREE, 999, 0, 0)).toEqual([]);
  });
});

describe("childOf", () => {
  /** A category with something said about every part of it. */
  const whiskey = ing(1, "Whiskey", 0, {
    brand: "House",
    desc: "The shelf of them",
    abv: 43,
    character: 3,
    type: 1,
    external: true,
    exclude_from_shots: true,
    bottle_ml: 750,
    bottle_cost: 32,
    image_light: "/static/images/ingredients/1_light.png?v=abc",
    image_dark: "/static/images/ingredients/1_dark.png?v=def",
    substitute_rank: 4,
  });

  it("files the new bottle inside it", () => {
    expect(childOf(whiskey).parent_id).toBe(1);
  });

  it("brings down everything about the liquid", () => {
    // All of it retyped by hand before, for every bottle, when the tree knew.
    expect(childOf(whiskey)).toMatchObject({
      abv: 43,
      character: 3,
      type: 1,
      external: true,
      exclude_from_shots: true,
      bottle_ml: 750,
      bottle_cost: 32,
    });
  });

  it("leaves the names blank", () => {
    // A bottle is a different bottle. Inheriting "Whiskey" would only mean
    // clearing it first.
    expect(childOf(whiskey)).toMatchObject({
      name: "",
      name_pattern: "",
      brand: "",
      desc: "",
    });
  });

  it("does not take the category's pictures", () => {
    // Not about labels: a stored picture's address is built from the row id,
    // so two rows holding one address share one file on disk -- and removing
    // either picture would delete the other's.
    expect(childOf(whiskey)).toMatchObject({ image_light: "", image_dark: "" });
  });

  it("goes on the end of its siblings, and may stand in for them", () => {
    // Rank is about the order of the children, not about the parent.
    expect(childOf(whiskey)).toMatchObject({ substitute_rank: 0, can_substitute: true });
  });

  it("carries nothing at all from a category nobody has described", () => {
    const bare = ing(2, "Odds and ends", 0, {
      abv: 0,
      character: 0,
      type: 0,
    });

    expect(childOf(bare)).toMatchObject({ abv: 0, character: 0, type: 0, external: false });
  });
});
