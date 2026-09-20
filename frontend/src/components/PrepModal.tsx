import ModalShell from "@/components/ModalShell";
import FinishingSteps from "@/components/FinishingSteps";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Hand } from "lucide-react";
import type { DrinkIngredient, DrinkStep } from "@/types";

/**
 * The half of the drink that has to happen before the pumps run.
 *
 * `FinishModal`'s argument, arriving one step earlier. Some recipes are not
 * poured into the glass somebody is holding: a shaken drink wants a shaker
 * under the spout, with ice in it, and an egg white in with the ice. None of
 * that can be asked for afterwards -- by then the machine has poured into
 * whatever was there, which was a glass, and the drink cannot be made.
 *
 * So this is a gate rather than a notice, and it waits. The countdown on the
 * card is already the defence against an accidental press; this is the
 * different question of whether the machine is pouring into the right thing,
 * and only the person standing there knows.
 *
 * Deliberately no timeout. A prompt that dismissed itself would pour into
 * whatever happened to be under the spout, which is the exact failure the
 * whole feature exists to prevent -- and it would do it while looking like the
 * machine had asked.
 *
 * Shown only when a recipe has something to say here, for the reason
 * `FinishModal` gives: a prompt on a drink that needs nothing is how people
 * learn to tap through the one that matters.
 */
export default function PrepModal({
  drinkName,
  steps,
  byHand,
  onPour,
  onCancel,
}: {
  drinkName: string;
  steps: DrinkStep[];
  byHand: (DrinkIngredient & { scaledMl: number })[];
  onPour: () => void;
  onCancel: () => void;
}) {
  return (
    <ModalShell label={`Set up your ${drinkName}`}>
      <Card>
        <CardContent className="space-y-4">
          <div className="flex items-center gap-2">
            <Hand className="h-5 w-5 shrink-0 text-primary" aria-hidden />
            <h2 className="text-xl font-bold">First, your turn</h2>
          </div>

          {/* Names the drink, as the finishing one does: this can arrive over a
              menu somebody has already started reading again. */}
          <p className="text-sm text-muted-foreground">
            The {drinkName} needs this doing before the machine can pour it:
          </p>

          {/* No garnish here. A garnish goes on a finished drink, and this is
              the other end of the recipe. */}
          <FinishingSteps steps={steps} byHand={byHand} garnish={null} />

          <div className="flex gap-2">
            {/* The affirmative is the one that pours, and it says what it is
                agreeing to rather than "OK": the machine is about to run
                pumps on the strength of this press. */}
            <Button className="flex-1" onClick={onPour}>
              It is ready — pour
            </Button>
            <Button variant="secondary" onClick={onCancel}>
              Not yet
            </Button>
          </div>
        </CardContent>
      </Card>
    </ModalShell>
  );
}
