import type { Drink, DrinkIngredient } from "@/types";

export function needsChoice(line: DrinkIngredient) {
  return (
    !!line.dispensed &&
    !!line.poured_as &&
    !!line.choice?.guest_alternatives?.includes(line.poured_as.ingredient_id)
  );
}
export function guestChoices(drink: Pick<Drink, "ingredients">) {
  return drink.ingredients.filter(needsChoice);
}
export function acceptedBottles(drink: Pick<Drink, "ingredients">): Record<string, number> {
  return Object.fromEntries(
    guestChoices(drink).map((i) => [i.ingredient_id, i.poured_as!.ingredient_id])
  );
}
