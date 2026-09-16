import { describe, it, expect } from "vitest";
import { proposeTidy, categoriesToCreate } from "./tidyNames";
import type { Ingredient } from "@/types";

const ing = (id: number, name: string, rest: Partial<Ingredient> = {}): Ingredient => ({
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
  abv: 0,
  character: 0,
  type: 0,
  external: false,
  image_light: "",
  image_dark: "",
  parent_id: 0,
  substitute_rank: 0,
  can_substitute: true,
  exclude_from_shots: false,
  components: [],
  ...rest,
});

const only = (list: Ingredient[], id: number) => proposeTidy(list).find((p) => p.id === id);

describe("reading a sort key back as a name", () => {
  it("puts the category word where it is spoken", () => {
    expect(only([ing(1, "Vermouth, Sweet")], 1)?.to).toBe("Sweet Vermouth");
  });

  it("splits on the first comma only", () => {
    expect(only([ing(1, "Rum, Dark, Overproof")], 1)?.to).toBe("Dark, Overproof Rum");
  });

  it("files under the category when one already exists", () => {
    const list = [ing(1, "Vodka"), ing(2, "Vodka, Bacon Infused")];
    expect(only(list, 2)).toMatchObject({
      to: "Bacon Infused Vodka",
      parentId: 1,
      createParent: "",
    });
  });

  it("matches an existing category whatever its case", () => {
    const list = [ing(1, "TEQUILA"), ing(2, "Tequila, Silver")];
    expect(only(list, 2)?.parentId).toBe(1);
  });

  it("offers to create the category when there is none", () => {
    expect(only([ing(1, "Bitters, Angostura")], 1)).toMatchObject({
      to: "Angostura Bitters",
      parentId: 0,
      createParent: "Bitters",
    });
  });

  it("names each category to create once, however many want it", () => {
    const list = [ing(1, "Rum, Dark"), ing(2, "Rum, Light"), ing(3, "Vermouth, Dry")];
    expect(categoriesToCreate(proposeTidy(list)).sort()).toEqual(["Rum", "Vermouth"]);
  });

  it("leaves a name that is already a name alone", () => {
    expect(only([ing(1, "Eagle Rare 10 Year")], 1)).toBeUndefined();
  });

  it("does not rewrite a name that is already grouping things", () => {
    // Whoever filed bottles under "Bitters, Orange" meant that name.
    const list = [ing(1, "Bitters, Orange"), ing(2, "Regans'", { parent_id: 1 })];
    expect(only(list, 1)).toBeUndefined();
  });

  it("never files something under itself", () => {
    // A "Rum" that is itself called "Rum, Dark" would otherwise match its own head.
    const list = [ing(1, "Rum, Dark")];
    expect(only(list, 1)?.parentId).toBe(0);
  });
});

describe("stray whitespace", () => {
  it("is proposed on its own when there is nothing else to do", () => {
    expect(only([ing(1, "Creme de Menthe ", { brand: "Generic " })], 1)).toMatchObject({
      to: "Creme de Menthe",
      brand: "Generic",
      trimOnly: true,
    });
  });

  it("is cleaned up as part of a rename too", () => {
    expect(only([ing(1, "Tequila, Coffee Infused ", { brand: "Homemade " })], 1)).toMatchObject({
      to: "Coffee Infused Tequila",
      brand: "Homemade",
      trimOnly: false,
    });
  });

  it("leaves a tidy row out of the list entirely", () => {
    expect(proposeTidy([ing(1, "Campari", { brand: "Campari" })])).toEqual([]);
  });
});
