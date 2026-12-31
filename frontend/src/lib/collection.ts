import recipes from "../../../ui/catalog/recipes.json";
import type { Drink } from "@/types";

type Reference = { aliases: string[]; reference: string; featured: string; rank: number };
const library = new Map<string, Reference>(Object.entries(recipes));

export function referenceFor(drink: Pick<Drink, "name">) {
  return library.get(drink.name.trim());
}

export function normalizeQuery(text: string) {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[’‘]/g, "'")
    .toLowerCase();
}

export function featuredGroup(drink: Drink) {
  return drink.style_shown && drink.on_menu ? referenceFor(drink)?.featured : undefined;
}
