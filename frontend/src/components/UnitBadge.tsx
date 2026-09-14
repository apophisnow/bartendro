import type { UnitName } from "@/types";
import { recipeUnitKind } from "@/formula";
import { Badge } from "@/components/ui/badge";

/**
 * Says whether a recipe is a ratio or real amounts.
 *
 * A parts recipe scales to whatever serving size it is given; one written in ml
 * or oz already states its own size. That decides whether the editor asks for a
 * size at all, so it is worth seeing without opening the recipe.
 */
export default function UnitBadge({
  ingredients,
}: {
  ingredients: { value: number; unit: UnitName }[];
}) {
  const { kind, label } = recipeUnitKind(ingredients);
  if (kind === "empty") return null;

  return (
    <Badge
      variant="outline"
      className="shrink-0 font-normal"
      title={
        kind === "parts"
          ? "A ratio -- pours at whatever serving size it is given"
          : "Real amounts -- the recipe sets its own serving size"
      }
    >
      {label}
    </Badge>
  );
}
