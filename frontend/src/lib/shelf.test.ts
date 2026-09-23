import { describe, it, expect } from "vitest";
import { shelfGroups } from "./shelf";
import type { Vessel } from "@/types";

/** Enough of a bottle for the only rule this module has. */
const bottle = (over: Partial<Vessel> & { id: number }) =>
  ({
    nfc_uid: "",
    label: "",
    ingredient_id: 3,
    capacity_ml: 750,
    type_id: 0,
    remaining_ml: 750,
    cost: 24,
    ...over,
  }) as Vessel;

describe("shelfGroups", () => {
  it("folds a case into one row with a count", () => {
    const rows = shelfGroups([bottle({ id: 1 }), bottle({ id: 2 }), bottle({ id: 3 })]);
    expect(rows).toHaveLength(1);
    expect(rows[0].count).toBe(3);
  });

  it("stands the group on its first member", () => {
    // Which is the one a drag moves, so the row has to carry it.
    const rows = shelfGroups([bottle({ id: 7 }), bottle({ id: 8 })]);
    expect(rows[0].vessel.id).toBe(7);
  });

  it("keeps a part-used bottle out of the full ones", () => {
    // The row says how much is left, so two rows that disagree about it are
    // two rows -- and picking up "one of the six" must not hand you the one
    // with a third of a bottle in it.
    const rows = shelfGroups([bottle({ id: 1 }), bottle({ id: 2, remaining_ml: 250 })]);
    expect(rows.map((r) => r.count)).toEqual([1, 1]);
  });

  it("keeps a differently sized bottle out", () => {
    const rows = shelfGroups([bottle({ id: 1 }), bottle({ id: 2, capacity_ml: 1750 })]);
    expect(rows).toHaveLength(2);
  });

  it("keeps a differently priced one out", () => {
    // Bought on offer and bought at list are not the same stock, however
    // alike they look -- and what a pour costs comes off this number.
    const rows = shelfGroups([bottle({ id: 1 }), bottle({ id: 2, cost: 19 })]);
    expect(rows).toHaveLength(2);
  });

  it("never folds a tagged bottle in", () => {
    // A tag is an identity: somebody put a sticker on that one so they could
    // find that one. "2×" over two identities hides which the drag is about.
    const rows = shelfGroups([
      bottle({ id: 1, nfc_uid: "04A1" }),
      bottle({ id: 2, nfc_uid: "04A2" }),
    ]);
    expect(rows.map((r) => r.count)).toEqual([1, 1]);
  });

  it("folds bottles that share a label", () => {
    // The case that was missed. A label typed once for a whole case -- "Gin"
    // on six of them -- is the commonest thing in the box, and treating any
    // label as a reason to keep bottles apart stopped every such case from
    // folding at all.
    const rows = shelfGroups([bottle({ id: 1, label: "Gin" }), bottle({ id: 2, label: "Gin" })]);
    expect(rows).toHaveLength(1);
    expect(rows[0].count).toBe(2);
  });

  it("keeps bottles with different labels apart", () => {
    // Which is what somebody writing on them meant by it.
    const rows = shelfGroups([
      bottle({ id: 1, label: "gin 2" }),
      bottle({ id: 2, label: "gin 3" }),
    ]);
    expect(rows).toHaveLength(2);
  });

  it("keeps a labelled one apart from an unlabelled one", () => {
    const rows = shelfGroups([bottle({ id: 1, label: "gin 2" }), bottle({ id: 2 })]);
    expect(rows).toHaveLength(2);
  });

  it("leaves the order alone", () => {
    // A group sits where its first member sat, so folding does not reorder a
    // shelf somebody is looking at.
    const rows = shelfGroups([
      bottle({ id: 1, ingredient_id: 9 }),
      bottle({ id: 2 }),
      bottle({ id: 3, ingredient_id: 9 }),
    ]);
    expect(rows.map((r) => [r.vessel.id, r.count])).toEqual([
      [1, 2],
      [2, 1],
    ]);
  });

  it("is empty for an empty shelf", () => {
    expect(shelfGroups([])).toEqual([]);
  });
});
