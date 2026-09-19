import { measurableAmount } from "@/formula";
import { useUnits } from "@/hooks/useUnits";
import type { DrinkIngredient, DrinkStep } from "@/types";

/**
 * What is left for a person to do, once the pumps have stopped.
 *
 * Shared, because it is now said in three places and they have to agree: on
 * the open card before pouring, in the modal that catches whoever never opened
 * it, and on the way out of a drink nobody chose.
 *
 * A written method wins outright over the list of by-hand ingredients. An
 * author who wrote "dry shake, then shake with ice" has already accounted for
 * the egg white, and printing "Add 15 ml Egg White" underneath their own
 * instructions is the same job described twice by two people who disagree
 * about the order.
 */
export default function FinishingSteps({
  steps,
  byHand,
  garnish,
}: {
  steps: DrinkStep[];
  byHand: (DrinkIngredient & { scaledMl: number })[];
  /** The closing line the garnishes imply, worked out by `garnishStep`. */
  garnish: string | null;
}) {
  const units = useUnits();

  if (steps.length > 0) {
    return (
      <ol className="ml-4 list-decimal space-y-1 text-sm text-muted-foreground">
        {steps.map((s) => (
          <li key={s.id}>{s.text}</li>
        ))}
        {garnish && <li>{garnish}</li>}
      </ol>
    );
  }

  return (
    <ul className="ml-4 list-disc space-y-1 text-sm text-muted-foreground">
      {byHand
        .filter((i) => i.type !== "garnish")
        .map((i) => (
          <li key={i.ingredient_id}>
            Add {measurableAmount(i, i.scaledMl, units.metric)} {i.name}
          </li>
        ))}
      {garnish && <li>{garnish}</li>}
    </ul>
  );
}
