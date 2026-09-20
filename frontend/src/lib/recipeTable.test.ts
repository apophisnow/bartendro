import { describe, it, expect } from "vitest";
import type { Drink } from "@/types";
import {
  NOTHING_NARROWED,
  narrowDrinks,
  nextSort,
  sortDrinks,
  troubles,
  type Sort,
} from "./recipeTable";

const drink = (
  name: string,
  extra: { style?: string; lines?: number; on_menu?: boolean; available?: boolean } = {}
) =>
  ({
    id: name.length,
    name,
    style: extra.style ?? "classic",
    on_menu: extra.on_menu ?? true,
    available: extra.available ?? true,
    ingredients: Array.from({ length: extra.lines ?? 3 }, () => ({})),
  }) as unknown as Drink;

const names = (drinks: Drink[]) => drinks.map((d) => d.name);

describe("nextSort", () => {
  it("goes up, then down, then back to how it arrived", () => {
    // The third press matters: without it a sorted table has quietly lost the
    // order the machine sent, which for recipes is their order on the menu.
    let sort: Sort | null = null;

    sort = nextSort(sort, "name");
    expect(sort).toEqual({ key: "name", desc: false });

    sort = nextSort(sort, "name");
    expect(sort).toEqual({ key: "name", desc: true });

    expect(nextSort(sort, "name")).toBeNull();
  });

  it("starts again at the top on a different column", () => {
    expect(nextSort({ key: "name", desc: true }, "style")).toEqual({
      key: "style",
      desc: false,
    });
  });
});

describe("sortDrinks", () => {
  const list = [
    drink("Negroni", { style: "classic", lines: 3 }),
    drink("aviation", { style: "", lines: 4, available: false }),
    drink("Boulevardier", { style: "Deluxxxee", lines: 5, on_menu: false }),
  ];

  it("leaves the list alone when nothing is sorted", () => {
    expect(sortDrinks(list, null)).toBe(list);
  });

  it("sorts by name without minding the case", () => {
    expect(names(sortDrinks(list, { key: "name", desc: false }))).toEqual([
      "aviation",
      "Boulevardier",
      "Negroni",
    ]);
  });

  it("brings what cannot be poured to the top on the first press", () => {
    // Which is the whole reason somebody presses that heading.
    expect(names(sortDrinks(list, { key: "available", desc: false }))[0]).toBe("aviation");
    expect(names(sortDrinks(list, { key: "on_menu", desc: false }))[0]).toBe("Boulevardier");
  });

  it("counts ingredients as numbers, not as words", () => {
    // 10 before 9, which is what sorting these as strings would give.
    const many = [drink("Ten", { lines: 10 }), drink("Nine", { lines: 9 })];

    expect(names(sortDrinks(many, { key: "ingredients", desc: false }))).toEqual(["Nine", "Ten"]);
  });

  it("puts an unfiled recipe last, either way up", () => {
    // It is the absence of a section, not a section whose name sorts first.
    expect(names(sortDrinks(list, { key: "style", desc: false })).at(-1)).toBe("aviation");
    expect(names(sortDrinks(list, { key: "style", desc: true })).at(-1)).toBe("aviation");
  });

  it("breaks a tie by name, so a column does not shuffle its own rows", () => {
    const tied = [
      drink("Sidecar", { lines: 3 }),
      drink("Daiquiri", { lines: 3 }),
      drink("Martini", { lines: 3 }),
    ];

    expect(names(sortDrinks(tied, { key: "ingredients", desc: false }))).toEqual([
      "Daiquiri",
      "Martini",
      "Sidecar",
    ]);
  });

  it("does not disturb the list it was given", () => {
    const before = names(list);
    sortDrinks(list, { key: "name", desc: true });
    expect(names(list)).toEqual(before);
  });
});

describe("narrowDrinks", () => {
  const list = [
    drink("Negroni"),
    drink("Aviation", { available: false }),
    drink("Boulevardier", { on_menu: false, available: false }),
    drink("Sidecar", { style: "" }),
  ];

  it("is everything until something is asked of it", () => {
    expect(narrowDrinks(list, NOTHING_NARROWED)).toHaveLength(4);
  });

  it("finds what cannot be poured", () => {
    expect(names(narrowDrinks(list, { ...NOTHING_NARROWED, missing: true }))).toEqual([
      "Aviation",
      "Boulevardier",
    ]);
  });

  it("asks for both at once, not either", () => {
    // Off the menu *and* unpourable is the recipe nobody will notice is
    // broken, which is the pair worth being able to ask for.
    expect(
      names(narrowDrinks(list, { ...NOTHING_NARROWED, missing: true, offMenu: true }))
    ).toEqual(["Boulevardier"]);
  });

  it("matches the name or the section", () => {
    expect(names(narrowDrinks(list, { ...NOTHING_NARROWED, query: "negro" }))).toEqual(["Negroni"]);
    expect(narrowDrinks(list, { ...NOTHING_NARROWED, query: "classic" })).toHaveLength(3);
  });

  it("filters to one section, and to no section", () => {
    expect(names(narrowDrinks(list, { ...NOTHING_NARROWED, style: "" }))).toEqual(["Sidecar"]);
    expect(narrowDrinks(list, { ...NOTHING_NARROWED, style: "classic" })).toHaveLength(3);
  });
});

describe("troubles", () => {
  it("counts each kind of trouble on its own", () => {
    const list = [
      drink("Negroni"),
      drink("Aviation", { available: false }),
      drink("Boulevardier", { on_menu: false, available: false }),
    ];

    expect(troubles(list)).toEqual({ missing: 2, offMenu: 1 });
  });
});
