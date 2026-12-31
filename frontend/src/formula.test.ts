import { acceptedBottles } from "./lib/guestChoices";
import { describe, it, expect } from "vitest";
import { baseSpirits, garnishStep, measurableAmount, planPour, recipeStrength } from "./formula";
import type { DrinkIngredient } from "./types";

/**
 * One recipe line.
 *
 * `abv` is what makes a line alcoholic -- not its flavour, which is a separate
 * axis and the point of several tests below. A spirit is spelled as a strength
 * with no flavour, because that is what a bottle of gin is: nothing on the
 * palate axis is meant to reach for it.
 */
const line = (
  name: string,
  ml: number,
  character: DrinkIngredient["character"],
  rest: Partial<DrinkIngredient> = {}
): DrinkIngredient => ({
  choice: null,
  preferred_name: "",
  expected_abv: null,
  ingredient_id: name.length,
  name,
  short_name: name,
  poured_as: null,
  made_from: null,
  abv: 0,
  character,
  // What kind of bottle it is, which is a different question -- and the one a
  // garnish is decided by. Every line here that is not overridden is simply a
  // thing the machine pours.
  type: "mixer",
  external: false,
  value: ml,
  unit: "ml",
  amount: `${ml} ml`,
  ml,
  role: "machine",
  dispensed: true,
  manual: false,
  by_hand: false,
  step_id: null,
  parts: ml,
  ...rest,
});

/**
 * A bottle on the bar rather than plumbed in.
 *
 * Until character and delivery were separate columns this could not be said:
 * marking it hand-poured meant giving up saying it was a spirit, so every
 * recipe containing one reported as though there were no alcohol in the glass.
 */
const byHand = (name: string, ml: number, character: DrinkIngredient["character"]) =>
  line(name, ml, character, { external: true, role: "hand", dispensed: false, manual: true });

/** A bottle of spirit: a strength, and nothing the palate axis should touch. */
const spirit = (name: string, ml: number, rest: Partial<DrinkIngredient> = {}) =>
  line(name, ml, "none", { abv: 40, type: "alcohol", ...rest });

/** A spirit on the bar rather than on a pump. */
const spiritByHand = (name: string, ml: number) =>
  spirit(name, ml, { external: true, role: "hand", dispensed: false, manual: true });

describe("an ingredient nobody pumps still counts", () => {
  it("can be the base spirit", () => {
    const drink = [spiritByHand("Chartreuse", 45), line("Lime", 20, "tart")];
    expect(baseSpirits(drink).map((i) => i.name)).toEqual(["Chartreuse"]);
  });

  it("carries its alcohol into the drink's strength", () => {
    const abv = new Map([[3, 40]]);
    const pumped = recipeStrength([spirit("Gin", 45)], 65, abv);
    const handed = recipeStrength([spiritByHand("Gin", 45)], 65, abv);
    expect(handed.effectiveAbv).toBeCloseTo(pumped.effectiveAbv, 5);
    expect(handed.effectiveAbv).toBeGreaterThan(0);
  });

  it("is doubled by the strength control like any other base spirit", () => {
    const drink = [spiritByHand("Chartreuse", 45), line("Lime", 20, "tart")];
    const plan = planPour(drink, { strength: 2 });
    // Nobody pumps it, so the instruction is what changes -- and it has to
    // say 90, or the person pouring makes a single while the screen says
    // double.
    expect(plan.byHand.find((i) => i.name === "Chartreuse")?.scaledMl).toBeCloseTo(90, 5);
    expect(plan.pours.find((p) => p.name === "Chartreuse")).toBeUndefined();
  });

  it("does not drag a mixer along with it", () => {
    const drink = [spiritByHand("Chartreuse", 45), line("Lime", 20, "tart")];
    const plan = planPour(drink, { strength: 2 });
    expect(plan.pours.find((p) => p.name === "Lime")?.ml).toBeCloseTo(20, 5);
  });

  it("is not a base spirit when it is not alcohol", () => {
    const drink = [spirit("Gin", 45), byHand("Egg White", 30, "none")];
    expect(baseSpirits(drink).map((i) => i.name)).toEqual(["Gin"]);
  });
});

describe("a bottle can be sweet and alcoholic at once", () => {
  /**
   * The pair of facts that could not both be told.
   *
   * Alcohol used to be one of the flavours, so a liqueur had to pick: marked
   * Alcohol the sweetness control could not reach it, and marked Sweet the
   * machine believed there was no alcohol in it. The strength now comes off
   * `abv` and the flavour off the flavour, so both are simply true.
   */
  const sweetLiqueur = (name: string, ml: number) =>
    line(name, ml, "sweet", { abv: 40, type: "alcohol" });

  it("counts as a spirit while still saying what it tastes of", () => {
    const drink = [sweetLiqueur("Chartreuse", 45), line("Lime", 20, "tart")];

    expect(baseSpirits(drink).map((i) => i.name)).toEqual(["Chartreuse"]);
    expect(drink[0].character).toBe("sweet");
  });

  it("is scaled by the strength control", () => {
    // What the old rule cost: an equal-parts drink built on a sweet liqueur
    // had no base at all, so asking for a double changed nothing.
    const drink = [sweetLiqueur("Amaretto", 45), line("Lemon", 20, "tart")];
    const plan = planPour(drink, { strength: 2 });

    expect(plan.pours.find((p) => p.name === "Amaretto")?.ml).toBeCloseTo(90, 5);
    expect(plan.pours.find((p) => p.name === "Lemon")?.ml).toBeCloseTo(20, 5);
  });

  it("carries its alcohol into the drink's strength", () => {
    const sweet = sweetLiqueur("Cointreau", 45);
    const strength = recipeStrength([sweet], 65, new Map([[sweet.ingredient_id, 40]]));

    expect(strength.effectiveAbv).toBeGreaterThan(0);
  });

  it("leaves a sweet bottle with no alcohol in it alone", () => {
    // Simple syrup is sweet and is not a spirit. The flavour says nothing
    // either way about that -- the strength does.
    const drink = [spirit("Bourbon", 60), line("Simple Syrup", 20, "sweet")];

    expect(baseSpirits(drink).map((i) => i.name)).toEqual(["Bourbon"]);
  });
});

describe("bitters", () => {
  /**
   * High proof, tiny amounts.
   *
   * Two dashes of a 44% bitters is under a millilitre of liquid. It has no
   * business being treated as something a drink is built on, and adjusting a
   * drink's strength by moving it would change nothing anyone could taste --
   * so it is not a base spirit, and it rides the size scale like any mixer.
   */
  const oldFashioned = () => [
    spirit("Bourbon", 60, { ingredient_id: 1, abv: 45 }),
    line("Simple Syrup", 10, "sweet", { ingredient_id: 2 }),
    line("Angostura", 1.84, "bitter", { ingredient_id: 3, abv: 44, unit: "dash", value: 2 }),
  ];

  it("is never what a drink is built on, however strong it is", () => {
    expect(baseSpirits(oldFashioned()).map((i) => i.name)).toEqual(["Bourbon"]);
  });

  it("is left alone when the drink is made a double", () => {
    const plan = planPour(oldFashioned(), { strength: 2 });
    expect(plan.pours.find((p) => p.name === "Bourbon")?.ml).toBeCloseTo(120, 5);
    expect(plan.pours.find((p) => p.name === "Angostura")?.ml).toBeCloseTo(1.8, 1);
  });

  it("scales with the size of the drink, like any other mixer", () => {
    const natural = 60 + 10 + 1.84;
    const plan = planPour(oldFashioned(), { targetMl: natural * 2 });
    expect(plan.pours.find((p) => p.name === "Angostura")?.ml).toBeCloseTo(3.7, 1);
  });

  it("moves the drink's strength by a fraction of a point", () => {
    const abv = new Map([
      [1, 45],
      [2, 0],
      [3, 44],
    ]);
    const withBitters = recipeStrength(oldFashioned(), 72, abv);
    const without = recipeStrength(oldFashioned().slice(0, 2), 72, abv);

    // Counted because it is true, not because it matters: under a point and a
    // half between them, on a drink of 38%.
    expect(withBitters.effectiveAbv * 100).toBeGreaterThan(without.effectiveAbv * 100);
    expect((withBitters.effectiveAbv - without.effectiveAbv) * 100).toBeLessThan(1.5);
  });

  it("can still be pumped when a recipe asks for it in millilitres", () => {
    const inMl = [
      spirit("Bourbon", 60, { ingredient_id: 1, abv: 45 }),
      line("Angostura", 5, "bitter", { ingredient_id: 3, abv: 44 }),
    ];
    const plan = planPour(inMl);
    expect(plan.pours.map((p) => p.name)).toContain("Angostura");
  });
});

describe("the closing garnish instruction", () => {
  const wheel = line("Lime Wheel", 0, "none", {
    type: "garnish",
    unit: "pcs",
    value: 1,
    ml: null,
  });
  const mint = line("Mint Sprig", 0, "none", {
    type: "garnish",
    unit: "pcs",
    value: 1,
    ml: null,
  });
  const cherries = line("Cherry", 0, "none", {
    type: "garnish",
    unit: "pcs",
    value: 2,
    ml: null,
  });
  const gin = spirit("Gin", 45);

  it("says nothing when there is nothing to garnish with", () => {
    expect(garnishStep([gin], [])).toBeNull();
  });

  it("names a single garnish", () => {
    expect(garnishStep([gin, wheel], [])).toBe("Garnish with Lime Wheel.");
  });

  it("joins several the way a person would read them", () => {
    expect(garnishStep([gin, wheel, mint], [])).toBe("Garnish with Lime Wheel and Mint Sprig.");
    expect(garnishStep([gin, wheel, mint, cherries], [])).toBe(
      "Garnish with Lime Wheel, Mint Sprig and 2 × Cherry."
    );
  });

  it("keeps quiet for any recipe that wrote its own method", () => {
    // A written method wins outright, which is the rule FinishingSteps
    // follows for by-hand ingredients too. An author who wrote the steps has
    // accounted for the garnish -- a muddled sprig and a perched one are not
    // interchangeable -- and if they left it out they left it out on purpose.
    expect(garnishStep([gin, mint], [{ text: "Garnish with a slapped mint sprig." }])).toBeNull();
    expect(garnishStep([gin, mint], [{ text: "Stir." }, { text: "GARNISH." }])).toBeNull();
  });

  it("keeps quiet even when the method never says the word", () => {
    // What the rule used to turn on, and the reason it changed. A method
    // reading "finish with the mint" got a second sentence bolted underneath
    // telling the guest to garnish with mint, while one that happened to use
    // the word got none. Whether a recipe has instructions is the question;
    // how they are worded is not.
    expect(garnishStep([gin, mint], [{ text: "Stir, then finish with the mint." }])).toBeNull();
    expect(garnishStep([gin, mint], [{ text: "Stir." }])).toBeNull();
  });

  it("is not fooled by a piece that is not a garnish", () => {
    const sugarCube = line("Sugar Cube", 0, "sweet", { unit: "pcs", value: 1, ml: null });
    expect(garnishStep([gin, sugarCube], [])).toBeNull();
  });
});

describe("planPour and the amounts that are not volumes", () => {
  // One egg white, two cherries. Quantized: there is no half of one, and the
  // server sends no millilitres for them -- see `shares_the_parts`.
  const quantized = (name: string, unit: "pcs" | "parts") =>
    line(name, 0, "none", {
      external: true,
      unit,
      value: 1,
      ml: null,
      amount: unit === "pcs" ? "1" : "1 part",
      role: "hand",
      dispensed: false,
      manual: true,
    });

  it("does not resize what has no size", () => {
    // The sliders move millilitres. A line with none is untouched by them,
    // which is why an egg white needs no rule of its own to stay one egg.
    for (const unit of ["pcs", "parts"] as const) {
      const drink = [spirit("Whiskey", 60), quantized("Egg White", unit)];

      for (const targetMl of [45, 120, 180]) {
        const plan = planPour(drink, { targetMl, strength: 2 });
        expect(plan.byHand.find((i) => i.name === "Egg White")?.scaledMl).toBe(0);
      }
    }
  });

  it("asks for it in the recipe's own words rather than in millilitres", () => {
    // What the card shows. "0 ml Egg White" would be worse than saying
    // nothing, and a share of the parts would be worse still.
    expect(measurableAmount(quantized("Egg White", "pcs"), 0)).toBe("1");
    expect(measurableAmount(quantized("Egg White", "parts"), 0)).toBe("1 part");
  });

  it("leaves the whole glass to the pumps", () => {
    // Nothing is held back for it, because the recipe never said how much it
    // is -- that is the guest's judgement, and the drink is still its size.
    const drink = [spirit("Whiskey", 60), quantized("Egg White", "pcs")];
    const plan = planPour(drink, { targetMl: 120 });

    expect(plan.pours.find((p) => p.name === "Whiskey")?.ml).toBeCloseTo(120, 5);
  });
});

it("keeps the recipe key while showing the actual product and strength", () => {
  const selected = spirit("Triple Sec", 15, {
    ingredient_id: 24,
    abv: 40,
    choice: { mode: "prefer", preferred: 51 },
    poured_as: { ingredient_id: 51, name: "Cointreau", short_name: "Cointreau" },
  });
  const result = planPour([selected], {});
  expect(result.pours[0]).toMatchObject({ ingredient_id: 51, requested_id: 24, ml: 15 });
  expect(result.ethanolMl).toBe(6);
});

it("binds guest approval to the requested ingredient and actual bottle", () => {
  const l = spirit("Bourbon", 60, {
    ingredient_id: 60,
    choice: { mode: "any", guest_alternatives: [7] },
    poured_as: { ingredient_id: 7, name: "Whiskey", short_name: "Whiskey" },
  });
  expect(acceptedBottles({ ingredients: [l] })).toEqual({ "60": 7 });
  expect(acceptedBottles({ ingredients: [{ ...l, poured_as: null }] })).toEqual({});
  expect(planPour([l]).pours[0]).toMatchObject({ requested_id: 60, ingredient_id: 7, ml: 60 });
});
