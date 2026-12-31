import { describe, expect, it } from "vitest";
import type { AdvisorData, AdvisorRecipe } from "@/types";
import { inventory } from "./advisor";
function snapshot(): AdvisorData {
  const recipe = (id: number, needs: Record<string, number>): AdvisorRecipe => ({
    id,
    name: "Drink " + id,
    needs,
    choices: {},
    flows: {},
    photo: "",
    rank: 0,
    classic: false,
    featured: false,
    pours: 0,
    requests: 0,
    manual: {},
    preparation: false,
  });
  return {
    slots: [
      { id: 10, bottle: 1, empty: false, daily: 10, remaining: 120 },
      { id: 11, bottle: 2, empty: false, daily: 0, remaining: null },
    ],
    bottles: [1, 2, 3, 4, 5].map((id) => ({
      id,
      name: "Bottle " + id,
      pumpable: true,
      price: id === 3 ? 20 : 0,
      size: 750,
      review: [],
      alternatives: [[id]],
      blends: {},
    })),
    recipes: [
      { ...recipe(1, { 1: 30 }), flows: { 1: 30 } },
      recipe(2, { 1: 20, 3: 20 }),
      { ...recipe(3, { 3: 20 }), requests: 5, manual: { Mint: 0 } },
      recipe(4, { 4: 30, 5: 20 }),
    ],
    pantry: {},
  };
}
describe("Inventory advisor", () => {
  it("ranks net gains, respects locks and never changes live stock", () => {
    const bar = inventory(snapshot());
    const [best] = bar.suggestions("Variety", [10], 1);
    expect(best.layout).toEqual([1, 3]);
    expect(best.net).toBe(2);
    expect(best.cost).toBe(20);
    expect(bar.suggestions("Variety", [10, 11], 1)).toEqual([]);
    expect(bar.current).toEqual([1, 2]);
    expect(bar.assess([4, 5]).lost.map((r) => r.id)).toEqual([1]);
    expect(bar.suggestions("Guest demand", [], 1)[0].score).toBe(5);
    expect(bar.suggestions("Budget", [], 1)[0].score).toBeCloseTo(0.1);
  });
  it("finds paired additions, capacity limits and bonus recipes", () => {
    const bar = inventory(snapshot());
    expect(bar.suggestions("Event", [], 2, [4])[0].added.sort()).toEqual([4, 5]);
    expect(bar.eventPlan([4], [10]).short).toBe(1);
    expect(bar.eventPlan([2], []).bonus.map((r) => r.id)).toEqual([1, 3]);
  });
  it("distinguishes missing pantry supplies and forecasts usable servings", () => {
    const d = snapshot();
    d.pantry.Mint = false;
    const bar = inventory(d);
    expect(bar.assess([1, 3]).net).toBe(1);
    expect(bar.servings(d.recipes[0])).toBe(4);
    expect(bar.health[0].days).toBe(12);
    expect(bar.health[1].ml).toBeNull();
  });
  it("shares an approved substitute and scales the shopping list with reserve", () => {
    const d = snapshot();
    d.bottles[2].alternatives.push([1]);
    const bar = inventory(d);
    expect(bar.eventPlan([2], []).required).toEqual([1]);
    expect(bar.shopping([2], [1], 10, 10)[0]).toMatchObject({
      label: "Bottle 1",
      ml: 440,
      short: 320,
      count: 1,
      cost: null,
    });
  });
  it("splits shopping volumes across composed ingredients", () => {
    const d = snapshot();
    d.bottles[2].alternatives.push([1, 2]);
    d.bottles[2].blends["1,2"] = { "1": 0.25, "2": 0.75 };
    const bar = inventory(d);
    expect(bar.shopping([3], [1, 2], 10, 0).find((row) => row.label === "Bottle 2")?.ml).toBe(150);
  });
});

it("distinguishes coverage from preferred bottles across simulation and shopping", () => {
  const d = snapshot();
  d.bottles[0].alternatives.push([4]);
  d.recipes[0].choices = { "1": { mode: "prefer", preferred: 4 } };
  const bar = inventory(d);
  const [plan] = bar.suggestions("Recipe fidelity", [], 1);
  expect(plan.improved.map((r) => r.id)).toEqual([1]);
  expect(plan.net).toBe(0);
  expect(bar.shopping([1], [1, 4], 2, 0)[0].label).toBe("Bottle 4");
  d.recipes[0].choices = { "1": { mode: "exact" } };
  expect(inventory(d).menu([4])).toEqual([]);
  d.recipes[0].choices = { "1": { mode: "any", alternatives: [5] } };
  expect(inventory(d).menu([5])).toEqual([d.recipes[0]]);
});

it("offers a named fallback only, without inheriting its other products", () => {
  const d = snapshot();
  d.recipes[0].choices = { "1": { mode: "any", guest_alternatives: [2] } };
  d.bottles[1].alternatives.push([5]);
  const bar = inventory(d);
  expect(bar.asksGuest(d.recipes[0], [1, 2])).toBe(false);
  expect(bar.asksGuest(d.recipes[0], [2])).toBe(true);
  expect(bar.assess([0, 2]).lost).toEqual([]);
  expect(bar.assess([0, 2]).downgraded).toEqual([d.recipes[0]]);
  expect(bar.assess([0, 5]).lost).toEqual([d.recipes[0]]);
});
