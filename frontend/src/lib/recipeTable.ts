import type { Drink } from "@/types";

/**
 * Ordering and narrowing the list of recipes.
 *
 * A bar's list is eighty rows and the questions asked of it are nearly always
 * about the exceptions -- which of these cannot be poured tonight, which are
 * off the menu, which has somebody left with one ingredient. The list answered
 * all of those by being read from top to bottom.
 *
 * Pure functions over drinks, so the table is left drawing rows: sorting is
 * the part where an off-by-one puts a drink in the wrong section of somebody's
 * evening, and here it can be tested without a table.
 */

export type SortKey = "name" | "style" | "ingredients" | "on_menu" | "available";

export interface Sort {
  key: SortKey;
  /** Reversed, which is the second press. */
  desc: boolean;
}

/** The key for recipes in no section, as the table groups them. */
const UNFILED = "";

/**
 * What a press on a column heading does.
 *
 * Three states rather than two: up, down, and back to the order it arrived in.
 * A sorted table with no way back is a table that has quietly lost whatever
 * order the machine sent, which for recipes is the order they sit in on the
 * menu.
 */
export function nextSort(current: Sort | null, key: SortKey): Sort | null {
  if (current?.key !== key) return { key, desc: false };
  return current.desc ? null : { key, desc: true };
}

/**
 * What one drink is worth on one column, for comparing against another.
 *
 * The two flags rank false below true, so the first press on either brings
 * what wants attention to the top: a column somebody clicks on called
 * "Pourable" is being clicked to find the ones that are not.
 */
function rank(key: SortKey, d: Drink): number | string {
  switch (key) {
    case "name":
      return d.name.toLowerCase();
    case "style":
      return d.style || UNFILED;
    case "ingredients":
      return d.ingredients.length;
    case "on_menu":
      return d.on_menu ? 1 : 0;
    case "available":
      return d.available ? 1 : 0;
  }
}

export function sortDrinks(drinks: Drink[], sort: Sort | null): Drink[] {
  if (!sort) return drinks;
  const dir = sort.desc ? -1 : 1;

  // Turned about by negating the comparison rather than by reversing the
  // result, so the two rules that are not about this column survive being
  // upside down: an unfiled recipe stays last, and rows tied on the column
  // stay in alphabetical order instead of running backwards.
  return [...drinks].sort((a, b) => {
    const left = rank(sort.key, a);
    const right = rank(sort.key, b);

    if (sort.key === "style" && left !== right) {
      if (left === UNFILED) return 1;
      if (right === UNFILED) return -1;
    }

    const by =
      typeof left === "string" && typeof right === "string"
        ? left.localeCompare(right)
        : Number(left) - Number(right);

    return by ? by * dir : a.name.toLowerCase().localeCompare(b.name.toLowerCase());
  });
}

export interface Narrow {
  /** Matched against the name and the section. */
  query: string;
  /** One section, or null for all of them. "" is the unfiled ones. */
  style: string | null;
  /** Only the ones nobody has put on the menu. */
  offMenu: boolean;
  /** Only the ones the machine cannot pour with what is loaded. */
  missing: boolean;
}

export const NOTHING_NARROWED: Narrow = {
  query: "",
  style: null,
  offMenu: false,
  missing: false,
};

/**
 * Everything that is asked of the list at once.
 *
 * The switches narrow rather than pick out: two of them on means both are
 * true of every row left, which is the question worth asking -- off the menu
 * *and* unpourable is a recipe nobody is going to notice is broken.
 */
export function narrowDrinks(drinks: Drink[], narrow: Narrow): Drink[] {
  const q = narrow.query.trim().toLowerCase();

  return drinks.filter((d) => {
    if (narrow.style !== null && (d.style || UNFILED) !== narrow.style) return false;
    if (narrow.offMenu && d.on_menu) return false;
    if (narrow.missing && d.available) return false;
    if (!q) return true;
    return `${d.name} ${d.style}`.toLowerCase().includes(q);
  });
}

/** How many of these the machine cannot pour, and how many are off the menu. */
export function troubles(drinks: Drink[]): { missing: number; offMenu: number } {
  return {
    missing: drinks.filter((d) => !d.available).length,
    offMenu: drinks.filter((d) => !d.on_menu).length,
  };
}
