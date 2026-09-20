import { describe, it, expect } from "vitest";
import { POUR_ROW, methodRows, movedTo, readMethod, stepRow } from "./recipeOrder";

/** What dnd-kit does to a list when something is dropped somewhere. */
const move = (rows: string[], from: number, to: number) => {
  const out = [...rows];
  out.splice(to, 0, ...out.splice(from, 1));
  return out;
};

describe("methodRows", () => {
  it("puts the pour where the recipe says it goes", () => {
    expect(methodRows(3, 0)).toEqual([POUR_ROW, "step:0", "step:1", "step:2"]);
    expect(methodRows(3, 2)).toEqual(["step:0", "step:1", POUR_ROW, "step:2"]);
    expect(methodRows(3, 3)).toEqual(["step:0", "step:1", "step:2", POUR_ROW]);
  });

  it("is the pour alone for a recipe with no method", () => {
    // Which is the whole method: the machine pours everything and hands it
    // over. Said as the row that is already there rather than as a sentence
    // that has to be taken away when a step is added.
    expect(methodRows(0, 0)).toEqual([POUR_ROW]);
    expect(methodRows(0, 4)).toEqual([POUR_ROW]);
  });

  it("holds the pour inside the list it belongs to", () => {
    // A count that outran its steps should draw oddly rather than not at all.
    expect(methodRows(2, 9)).toEqual(["step:0", "step:1", POUR_ROW]);
    expect(methodRows(2, -3)).toEqual([POUR_ROW, "step:0", "step:1"]);
  });
});

describe("readMethod", () => {
  it("reads back what it drew", () => {
    for (const before of [0, 1, 2, 3]) {
      expect(readMethod(methodRows(3, before)).stepsBeforePour).toBe(before);
    }
  });

  it("counts a step dragged across the pour as one that moved past it", () => {
    // Shake, POUR, strain -- and the shake is dragged below the pour, which
    // has to mean the machine now pours first.
    const rows = move(methodRows(2, 1), 0, 1);

    expect(rows).toEqual([POUR_ROW, "step:0", "step:1"]);
    expect(readMethod(rows)).toEqual({ order: [0, 1], stepsBeforePour: 0 });
  });

  it("counts the pour dragged across a step the same way", () => {
    // The other gesture, and the same answer: from the list's point of view
    // they are one thing.
    const rows = move(methodRows(2, 0), 0, 1);

    expect(rows).toEqual(["step:0", POUR_ROW, "step:1"]);
    expect(readMethod(rows)).toEqual({ order: [0, 1], stepsBeforePour: 1 });
  });

  it("keeps track of where each step went", () => {
    const rows = move(methodRows(3, 3), 2, 0);

    expect(readMethod(rows).order).toEqual([2, 0, 1]);
  });

  it("pours first when no pour row is in the list", () => {
    // A method with no rows at all, which is what every recipe meant before
    // any of this existed.
    expect(readMethod([])).toEqual({ order: [], stepsBeforePour: 0 });
  });
});

describe("movedTo", () => {
  it("follows a step to its new place", () => {
    // Recipe lines name a step by its position, so a rearranged method leaves
    // them pointing at whatever is in that slot now.
    const where = movedTo([2, 0, 1]);

    expect(where(2)).toBe(0);
    expect(where(0)).toBe(1);
    expect(where(1)).toBe(2);
  });

  it("leaves a line that named no step alone", () => {
    expect(movedTo([0, 1])(null)).toBeNull();
  });

  it("lets go of a step that is no longer there", () => {
    // Deleted out from under the line. Attaching it to whatever now sits at
    // that number would be worse than attaching it to nothing.
    expect(movedTo([0, 1])(7)).toBeNull();
  });
});

describe("stepRow", () => {
  it("is what readMethod reads", () => {
    expect(readMethod([stepRow(4), POUR_ROW]).order).toEqual([4]);
  });
});
