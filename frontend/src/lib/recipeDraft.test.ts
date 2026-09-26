import { describe, it, expect } from "vitest";
import type { Drink } from "@/types";
import { draftFrom, newDraft } from "./recipeDraft";

/**
 * A drink as the machine reports one, with the two flags set separately.
 *
 * `on_menu` is the recipe's own: somebody put it on the menu. `available` is
 * tonight's answer, worked out from what is loaded on the pumps.
 */
const drink = (on_menu: boolean, available: boolean) =>
  ({
    id: 7,
    name: "Aviation",
    desc: "Floral, slightly sweet, slightly sour.",
    style_id: 2,
    sugg_size: 120,
    on_menu,
    available,
    image_light: "",
    image_dark: "",
    steps: [],
    steps_before_pour: 0,
    ingredients: [],
  }) as unknown as Drink;

describe("draftFrom", () => {
  it("opens the switch on the stored flag, not on tonight's stock", () => {
    // The one that bit: Aviation is on the menu and short of crème de violette,
    // so the machine says available: false. Reading that put the switch in the
    // off position over a drink that was on the menu.
    expect(draftFrom(drink(true, false)).available).toBe(true);
  });

  it("and off when it really is off the menu", () => {
    // Pourable or not, which is the other half of the same confusion.
    expect(draftFrom(drink(false, true)).available).toBe(false);
    expect(draftFrom(drink(false, false)).available).toBe(false);
  });

  it("carries the rest of the recipe across unchanged", () => {
    const draft = draftFrom(drink(true, true));

    expect(draft.id).toBe(7);
    expect(draft.name).toBe("Aviation");
    expect(draft.sugg_size).toBe(120);
  });
});

/**
 * One recipe line as the machine reports it.
 *
 * The four by-hand-ish fields are set independently here on purpose: on the
 * wire they are worked out from tonight's bottles, and only `by_hand` is the
 * recipe's own. A test that set them consistently would agree with the bug.
 */
const withLine = (line: Record<string, unknown>) =>
  ({
    ...(drink(true, true) as unknown as Record<string, unknown>),
    ingredients: [
      {
        ingredient_id: 26,
        value: 17,
        unit: "ml",
        step_id: null,
        role: "hand",
        dispensed: false,
        manual: true,
        by_hand: false,
        ...line,
      },
    ],
  }) as unknown as Drink;

describe("draftFrom and the by-hand flag", () => {
  it("opens a by-hand line as by hand", () => {
    // What the editor could not show: the recipe says a person pours this.
    // It used to compute `manual && dispensed` -- two fields that are exact
    // negations -- so every line opened as machine-poured whatever was
    // stored, and saving wrote that back over the recipe.
    expect(draftFrom(withLine({ by_hand: true })).ingredients[0].manual).toBe(true);
  });

  it("opens a pumped line as pumped", () => {
    expect(
      draftFrom(withLine({ by_hand: false, role: "machine", dispensed: true, manual: false }))
        .ingredients[0].manual
    ).toBe(false);
  });

  it("does not read a missing bottle as a by-hand line", () => {
    // The distinction the draft exists to make: nothing is pouring this
    // tonight, but the recipe never asked anybody to pour it by hand.
    const missing = withLine({ by_hand: false, role: "missing", dispensed: false, manual: true });
    expect(draftFrom(missing).ingredients[0].manual).toBe(false);
  });

  it("does not read an external bottle as a by-hand line either", () => {
    // Bitters on the bar: the machine reports role "hand", but the recipe
    // did not say so and editing it must not start saying so.
    const external = withLine({
      by_hand: false,
      external: true,
      role: "hand",
      dispensed: false,
      manual: true,
    });
    expect(draftFrom(external).ingredients[0].manual).toBe(false);
  });
});

describe("newDraft", () => {
  it("starts a recipe on the menu", () => {
    // Somebody writing one is adding it to the bar, not hiding it.
    expect(newDraft().available).toBe(true);
    expect(newDraft().id).toBe(0);
  });
});
