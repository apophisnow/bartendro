import { describe, it, expect } from "vitest";
import type { Drink, DrinkIngredient, DrinkStep } from "@/types";
import { isHandCrafted, isVirgin } from "./sections";

const line = (abv: number, rest: Partial<DrinkIngredient> = {}) =>
  ({ ingredient_id: 1, name: "x", abv, dispensed: true, ml: 30, ...rest }) as DrinkIngredient;

const step = (text: string) => ({ id: 1, text }) as DrinkStep;

const drink = (ingredients: DrinkIngredient[], steps: DrinkStep[] = []) =>
  ({ ingredients, steps }) as unknown as Drink;

describe("virgin", () => {
  it("is a recipe with no alcohol anywhere in it", () => {
    expect(isVirgin(drink([line(0), line(0)]))).toBe(true);
  });

  it("is not one with a spirit in it", () => {
    expect(isVirgin(drink([line(0), line(40)]))).toBe(false);
  });

  it("counts a line nobody pumps", () => {
    // A drink finished by hand with a float of rum is not a virgin drink, and
    // the person drinking it does not care which part the machine poured.
    const float = line(40, { dispensed: false, ml: 15 });

    expect(isVirgin(drink([line(0), float]))).toBe(false);
  });

  it("counts a dash of something strong", () => {
    // Bitters are 45% and tiny. Tiny is not none.
    expect(isVirgin(drink([line(0), line(45, { ml: 1.8 })]))).toBe(false);
  });

  it("allows a dash of bitters, which is what a bar means by the word", () => {
    // Two dashes of Angostura is under a millilitre of 45%.
    const dash = line(45, { type: "bitters", unit: "dash", ml: 1.8 } as Partial<DrinkIngredient>);

    expect(isVirgin(drink([line(0), dash]))).toBe(true);
  });

  it("does not, for a bar that has asked for none at all", () => {
    // Somebody avoiding alcohol for religious reasons is not asking about the
    // dose, and this is the one heading they should not have to ask about.
    const dash = line(45, { type: "bitters", unit: "dash", ml: 1.8 } as Partial<DrinkIngredient>);

    expect(isVirgin(drink([line(0), dash]), false)).toBe(false);
  });

  it("never lets a spirit through on the bitters rule", () => {
    // The kind is the shelf's answer about the bottle, not a way to file gin
    // somewhere it would be poured to somebody who asked for none.
    const gin = line(40, { type: "alcohol" } as Partial<DrinkIngredient>);

    expect(isVirgin(drink([line(0), gin]))).toBe(false);
    expect(isVirgin(drink([line(0), gin]), true)).toBe(false);
  });

  it("is not troubled by a bitters with no alcohol in it", () => {
    // There is one on the machine this was written for, at 0%. It was never
    // disqualifying anything, with the rule either way up.
    const soft = line(0, { type: "bitters" } as Partial<DrinkIngredient>);

    expect(isVirgin(drink([line(0), soft]), false)).toBe(true);
  });

  it("is not an empty recipe", () => {
    // "Every one of no ingredients has no alcohol" is true and useless: that
    // is an unfinished recipe, not a soft drink.
    expect(isVirgin(drink([]))).toBe(false);
  });
});

describe("hand crafted", () => {
  it("is a recipe with a written step", () => {
    expect(isHandCrafted(drink([line(40)], [step("Shake with ice.")]))).toBe(true);
  });

  it("is not a recipe the machine finishes by itself", () => {
    expect(isHandCrafted(drink([line(40)]))).toBe(false);
  });

  it("is not a recipe that only carries a garnish", () => {
    // The menu offers "add the cherry" on its own for any drink that has one,
    // so a section built on that would be about garnishes rather than craft --
    // and would hold most of the menu.
    const cherry = line(0, { dispensed: false, ml: null, unit: "pcs" } as Partial<DrinkIngredient>);

    expect(isHandCrafted(drink([line(40), cherry]))).toBe(false);
  });

  it("does not mind which side of the pour the step is on", () => {
    // Shaken first or strained after, somebody is making it either way.
    expect(isHandCrafted(drink([line(40)], [step("Strain into a coupe.")]))).toBe(true);
  });
});
