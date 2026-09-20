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

describe("newDraft", () => {
  it("starts a recipe on the menu", () => {
    // Somebody writing one is adding it to the bar, not hiding it.
    expect(newDraft().available).toBe(true);
    expect(newDraft().id).toBe(0);
  });
});
