import { describe, it, expect } from "vitest";
import type { Drink, DrinkIngredient } from "@/types";
import { glassOf, pourOf, readInstead, writeInstead } from "./cutoff";

describe("what a guest gets instead", () => {
  it("reads a bottle and a recipe back", () => {
    expect(readInstead("ingredient:90")).toEqual({ kind: "ingredient", id: 90 });
    expect(readInstead("drink:12")).toEqual({ kind: "drink", id: 12 });
  });

  it("is nothing until a bar chooses", () => {
    expect(readInstead("")).toBeNull();
  });

  it("reads anything it does not understand as nothing chosen", () => {
    // Which is the same as never having set it: the guest is told no, as they
    // always were. A setting that cannot be read is not a reason to pour
    // something nobody picked.
    expect(readInstead("water")).toBeNull();
    expect(readInstead("ingredient:")).toBeNull();
    expect(readInstead("ingredient:0")).toBeNull();
    expect(readInstead("ingredient:-1")).toBeNull();
    expect(readInstead("bottle:90")).toBeNull();
  });

  it("round-trips", () => {
    for (const stored of ["ingredient:90", "drink:12"]) {
      expect(writeInstead(readInstead(stored))).toBe(stored);
    }
    expect(writeInstead(null)).toBe("");
  });
});

describe("how much of a bottle", () => {
  it("fills the glass in front of them", () => {
    // Already the ceiling rather than the brim: the headroom rule is applied
    // once, on the server, when it builds the session.
    expect(glassOf(340, 150)).toBe(340);
  });

  it("falls back to a drink's worth when nobody is holding a measured glass", () => {
    expect(glassOf(0, 150)).toBe(150);
  });
});

describe("pouring a recipe instead", () => {
  const line = (id: number, ml: number | null, rest: Partial<DrinkIngredient> = {}) =>
    ({
      ingredient_id: id,
      name: `#${id}`,
      ml,
      dispensed: true,
      poured_as: null,
      ...rest,
    }) as unknown as DrinkIngredient;

  const drinkOf = (ingredients: DrinkIngredient[]) => ({ ingredients }) as unknown as Drink;

  it("is the lines the machine pours, at the recipe's own size", () => {
    expect(pourOf(drinkOf([line(1, 60), line(2, 90)]))).toEqual([
      { ingredient_id: 1, ml: 60 },
      { ingredient_id: 2, ml: 90 },
    ]);
  });

  it("pours what is loaded, not what the recipe named", () => {
    // A recipe asking for a category is answered by whatever is on a pump
    // beneath it, and the endpoint wants the thing that will actually pour.
    const swapped = line(1, 60, {
      poured_as: { ingredient_id: 7, name: "Ginger Ale", short_name: "Ginger Ale" },
    });

    expect(pourOf(drinkOf([swapped]))).toEqual([{ ingredient_id: 7, ml: 60 }]);
  });

  it("leaves out anything a person would have to add", () => {
    // Somebody turned down once is not then handed a list of jobs.
    const byHand = line(3, 15, { dispensed: false });

    expect(pourOf(drinkOf([line(1, 60), byHand]))).toEqual([{ ingredient_id: 1, ml: 60 }]);
  });

  it("leaves out a garnish, which has no volume at all", () => {
    expect(pourOf(drinkOf([line(1, 60), line(4, null)]))).toEqual([{ ingredient_id: 1, ml: 60 }]);
  });
});
