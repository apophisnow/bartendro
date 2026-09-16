import { describe, it, expect } from "vitest";
import { overflows, scaledToFit, totalMl } from "./fill";

const boulevardier = [
  { ingredient_id: 3, ml: 60 },
  { ingredient_id: 11, ml: 30 },
  { ingredient_id: 7, ml: 30 },
];

describe("whether it will fit", () => {
  it("adds the drink up", () => {
    expect(totalMl(boulevardier)).toBe(120);
  });

  it("knows a drink too big for the glass", () => {
    expect(overflows(340, 250)).toBe(true);
  });

  it("counts filling it to the brim as fitting", () => {
    expect(overflows(250, 250)).toBe(false);
  });

  it("has no opinion about a glass nobody measured", () => {
    // Which is most glasses, on most machines. An unmeasured glass and an
    // empty hand both read as 0, and both mean the ceiling there has always
    // been: none.
    expect(overflows(10_000, 0)).toBe(false);
  });
});

describe("the same drink, smaller", () => {
  it("scales everything by the one factor", () => {
    const fitted = scaledToFit(boulevardier, 60);
    expect(fitted).toEqual([
      { ingredient_id: 3, ml: 30 },
      { ingredient_id: 11, ml: 15 },
      { ingredient_id: 7, ml: 15 },
    ]);
  });

  it("keeps the proportions the drink was written in", () => {
    // Exactly, when the arithmetic comes out whole: half of 2:1:1 is 2:1:1.
    expect(scaledToFit(boulevardier, 60)).toEqual([
      { ingredient_id: 3, ml: 30 },
      { ingredient_id: 11, ml: 15 },
      { ingredient_id: 7, ml: 15 },
    ]);

    // And to within the millilitre the pumps work in when it does not: 90 ml
    // of a 120 ml drink is 22.5 ml of each mixer, and there is no such pour.
    // The promise is the drink's proportions, not a decimal place.
    const [base, ...rest] = scaledToFit(boulevardier, 90)!;
    expect(Math.abs(base.ml - rest[0].ml * 2)).toBeLessThanOrEqual(1);
    // And the two mixers stay equal to each other.
    expect(rest[0].ml).toBe(rest[1].ml);
  });

  it("never comes out over the capacity", () => {
    for (const capacity of [7, 33, 61, 99, 119]) {
      expect(totalMl(scaledToFit(boulevardier, capacity) ?? [])).toBeLessThanOrEqual(capacity);
    }
  });

  it("will not pour a bigger drink than was asked for", () => {
    expect(scaledToFit(boulevardier, 1000)).toEqual(boulevardier);
  });

  it("refuses rather than leave an ingredient out", () => {
    // Two drops of bitters in a long drink. Squeezed into an egg cup the
    // bitters round away to nothing, and a Boulevardier without the bitters
    // is not a smaller Boulevardier -- it is a different drink wearing the
    // name, which is the machine lying about what it poured.
    const withBitters = [...boulevardier, { ingredient_id: 9, ml: 2 }];
    expect(scaledToFit(withBitters, 10)).toBeNull();
  });

  it("has nothing to offer for an empty order or an unmeasured glass", () => {
    expect(scaledToFit([], 250)).toBeNull();
    expect(scaledToFit(boulevardier, 0)).toBeNull();
  });
});
