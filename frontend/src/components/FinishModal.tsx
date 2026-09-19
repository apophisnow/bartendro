import ModalShell from "@/components/ModalShell";
import FinishingSteps from "@/components/FinishingSteps";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Hand } from "lucide-react";
import type { DrinkIngredient, DrinkStep } from "@/types";

/**
 * The half of the drink the machine cannot make.
 *
 * A recipe's method lived on the back of the card, behind a tap nobody has to
 * make: the pour button is on the front, and holding it is the whole
 * interaction. So a guest could order a whiskey sour, watch it pour, and walk
 * off with the egg white still in the fridge and the shake unshaken -- the
 * machine having done its part perfectly and handed over something that is not
 * the drink they asked for.
 *
 * Which is worse than it sounds, because nothing looks wrong. The pour
 * finishes, the toast says poured, and the glass in their hand is a glass of
 * drink. There is no moment at which the machine appears to have left anything
 * out, so there is no moment at which anybody thinks to look.
 *
 * Hence after the pour and not before: this is the one instant when the
 * instructions are about the glass somebody is holding. Shown only when there
 * is something to say -- a drink the machine finishes by itself gets nothing,
 * because a modal that says "nothing to do" teaches people to dismiss the one
 * that matters.
 */
export default function FinishModal({
  drinkName,
  steps,
  byHand,
  garnish,
  onClose,
}: {
  drinkName: string;
  steps: DrinkStep[];
  byHand: (DrinkIngredient & { scaledMl: number })[];
  garnish: string | null;
  onClose: () => void;
}) {
  return (
    <ModalShell label={`Finish your ${drinkName}`}>
      <Card>
        <CardContent className="space-y-4">
          <div className="flex items-center gap-2">
            <Hand className="h-5 w-5 shrink-0 text-primary" aria-hidden />
            <h2 className="text-xl font-bold">Your turn</h2>
          </div>

          {/* Names the drink, because on a busy machine this can arrive over a
              menu somebody has already started reading again. */}
          <p className="text-sm text-muted-foreground">
            The {drinkName} is poured. It is not finished until you have done this:
          </p>

          <FinishingSteps steps={steps} byHand={byHand} garnish={garnish} />

          <Button className="w-full" onClick={onClose}>
            Done
          </Button>
        </CardContent>
      </Card>
    </ModalShell>
  );
}
