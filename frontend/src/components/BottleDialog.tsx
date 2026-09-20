import { useState } from "react";
import { toast } from "sonner";
import { loadBottle, refillContainer, saveContainer } from "@/api";
import { useUnits } from "@/hooks/useUnits";
import type { Container, Ingredient } from "@/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import VolumeInput from "@/components/VolumeInput";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";

/**
 * A fresh bottle, at whatever it cost this time.
 *
 * The entire cost model, expressed as one action. Two numbers describe the
 * bottle standing on the machine now; every pour writes down what it cost at
 * the moment it happened. Buying the same gin cheaper next month is this
 * dialog, and what is already in the log keeps the price it was poured at.
 *
 * On a pump carrying a tagged vessel the vessel goes back to full at the price
 * just typed — a new bottle is a full one, and the pour log prices from the
 * vessel that served it. The vessel takes the price by being refilled rather
 * than by being told: a rate times an amount, worked out once and stamped on,
 * so re-pricing this again next month leaves tonight's bottle alone.
 *
 * The catalogue figures are written either way. They are the fallback for
 * every untagged pump, and what a vessel is stamped with when somebody taps a
 * fresh one onto a pump.
 */
export default function BottleDialog({
  ingredient,
  container,
  onClose,
  onSaved,
}: {
  ingredient: Ingredient;
  /** The vessel standing on the pump, when the bar tags its bottles. */
  container?: Container | null;
  onClose: () => void;
  onSaved?: () => void;
}) {
  const units = useUnits();
  // The vessel's own figures lead where there is one: it is the bottle being
  // replaced, and the catalogue is only where a new one gets its first guess.
  const [size, setSize] = useState(String(container?.capacity_ml || ingredient.bottle_ml || 750));
  const [cost, setCost] = useState(String(container?.cost || ingredient.bottle_cost || ""));
  const [busy, setBusy] = useState(false);

  const ml = Number(size);
  const price = Number(cost);
  const perPour = ml > 0 && price > 0 ? (price / ml) * 44 : null;

  const save = async () => {
    setBusy(true);
    try {
      await loadBottle(ingredient.id, { bottle_ml: ml || 0, bottle_cost: price || 0 });
      if (container) {
        // The catalogue first, then the fill, because the fill prices itself
        // from the catalogue: there is no way to type a price onto a vessel
        // and no need for one. Its size follows the bottle it is standing in
        // for, and going back to full is what a new bottle means.
        await saveContainer(container.id, { capacity_ml: ml || 0 });
        await refillContainer(container.id);
      }
      toast.success(
        container ? `${ingredient.name} priced and full again` : `${ingredient.name} priced`
      );
      onSaved?.();
      onClose();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AlertDialog open onOpenChange={(open) => !open && onClose()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>New bottle of {ingredient.name}</AlertDialogTitle>
        </AlertDialogHeader>
        <div className="space-y-4">
          <p className="text-xs text-muted-foreground">
            What this bottle holds and what it cost. Drinks already poured keep the price they were
            poured at — this is the price from here on, so buying the next one cheaper is just
            typing the new number.
            {container ? " The bottle on the pump goes back to full." : ""}
          </p>
          <div className="flex gap-3">
            <label className="block flex-1 space-y-1">
              <span className="text-sm font-medium">Bottle</span>
              <div className="flex items-center gap-2">
                {/* Millilitres whatever the bar reads -- see `alwaysMl`. The
                    size of a bought bottle is a number off its label. */}
                <VolumeInput
                  min={0}
                  alwaysMl
                  value={ml}
                  aria-label="Bottle, in ml"
                  onCommit={(next) => setSize(String(next))}
                />
                <span className="text-xs text-muted-foreground">ml</span>
              </div>
            </label>
            <label className="block flex-1 space-y-1">
              <span className="text-sm font-medium">Cost</span>
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  inputMode="decimal"
                  min={0}
                  step="0.01"
                  value={cost}
                  placeholder="not priced"
                  aria-label={`Cost, in ${units.currency}`}
                  onChange={(e) => setCost(e.target.value)}
                />
                <span className="text-xs text-muted-foreground">{units.currency}</span>
              </div>
            </label>
          </div>
          {/* The figure anybody actually wants out of the two above. A price
              per millilitre is not something a person can picture. */}
          {perPour !== null && (
            <p className="text-sm text-muted-foreground">
              About {units.money(perPour)} per {units.volume(44)} measure.
            </p>
          )}
        </div>
        <AlertDialogFooter>
          <AlertDialogCancel onClick={onClose}>Cancel</AlertDialogCancel>
          <Button onClick={save} disabled={busy}>
            {busy ? "Saving..." : "Save"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
