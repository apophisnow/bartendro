import { describe, it, expect } from "vitest";
import { popularDrinks, recentCounts, POPULAR_COUNT, type Poured } from "./popular";

const drink = (id: number, name: string, extra: Partial<Poured> = {}): Poured => ({
  id,
  name,
  available: true,
  on_menu: true,
  pour_count: 0,
  ...extra,
});

const counts = (pairs: [number, number][]) => new Map(pairs);

describe("what the Popular section holds", () => {
  it("ranks by what has been poured lately", () => {
    const drinks = [drink(1, "Martini"), drink(2, "Negroni"), drink(3, "Mai Tai")];
    const got = popularDrinks(
      drinks,
      counts([
        [3, 9],
        [1, 4],
        [2, 1],
      ])
    );
    expect(got.map((d) => d.name)).toEqual(["Mai Tai", "Martini", "Negroni"]);
  });

  it("falls back to the all-time count before anything has been poured lately", () => {
    // A machine at the start of a party has no last week to go on, and an
    // empty section until somebody orders is a hole in the menu.
    const drinks = [drink(1, "Martini", { pour_count: 2 }), drink(2, "Negroni", { pour_count: 7 })];
    expect(popularDrinks(drinks, counts([])).map((d) => d.name)).toEqual(["Negroni", "Martini"]);
  });

  it("ignores the all-time count once there are recent pours", () => {
    // Otherwise the drink of the year outranks the drink of the evening for
    // the whole evening.
    const drinks = [drink(1, "Martini", { pour_count: 500 }), drink(2, "Negroni")];
    expect(popularDrinks(drinks, counts([[2, 1]])).map((d) => d.name)).toEqual(["Negroni"]);
  });

  it("leaves out anything that has never been poured", () => {
    const drinks = [drink(1, "Martini", { pour_count: 3 }), drink(2, "Untouched")];
    expect(popularDrinks(drinks, counts([])).map((d) => d.name)).toEqual(["Martini"]);
  });

  it("leaves out what the machine cannot pour", () => {
    // A section of refusals is worse than no section.
    const drinks = [drink(1, "Out of gin", { available: false, pour_count: 9 })];
    expect(popularDrinks(drinks, counts([[1, 9]]))).toEqual([]);
  });

  it("leaves out what the bar has taken off the menu", () => {
    // The arranger lists these; the customer menu is never sent them. Same
    // rule either way, which is why the rule is here and not on a screen.
    const drinks = [drink(1, "Retired", { on_menu: false, pour_count: 40 })];
    expect(popularDrinks(drinks, counts([[1, 40]]))).toEqual([]);
  });

  it("holds five at most", () => {
    const drinks = Array.from({ length: 9 }, (_, i) => drink(i + 1, `Drink ${i + 1}`));
    const recent = counts(drinks.map((d) => [d.id, 10 - d.id] as [number, number]));
    expect(popularDrinks(drinks, recent)).toHaveLength(POPULAR_COUNT);
    expect(popularDrinks(drinks, recent, 2)).toHaveLength(2);
  });

  it("breaks a tie on the name rather than on the order it was handed", () => {
    // The whole reason this is one function: the arranger and the menu hold
    // the same drinks in different orders, and a tie settled by arrival order
    // would have them showing two different sections.
    const menu = [drink(1, "Negroni"), drink(2, "Martini")];
    const arranger = [drink(2, "Martini"), drink(1, "Negroni")];
    const recent = counts([
      [1, 4],
      [2, 4],
    ]);
    expect(popularDrinks(menu, recent).map((d) => d.name)).toEqual(["Martini", "Negroni"]);
    expect(popularDrinks(arranger, recent).map((d) => d.name)).toEqual(["Martini", "Negroni"]);
  });

  it("does not reorder the list it was given", () => {
    const drinks = [drink(1, "Martini"), drink(2, "Negroni")];
    popularDrinks(drinks, counts([[2, 5]]));
    expect(drinks.map((d) => d.name)).toEqual(["Martini", "Negroni"]);
  });
});

describe("reading the trending report", () => {
  it("turns it into counts by drink", () => {
    const recent = recentCounts({
      drinks: [
        { drink_id: 7, count: 3 },
        { drink_id: 9, count: 1 },
      ],
    });
    expect(recent.get(7)).toBe(3);
    expect(recent.get(9)).toBe(1);
    expect(recent.size).toBe(2);
  });

  it("is empty when nothing has been poured, which is the fallback signal", () => {
    expect(recentCounts({ drinks: [] }).size).toBe(0);
  });
});
