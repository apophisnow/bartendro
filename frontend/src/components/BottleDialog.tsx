import { useState } from "react";
import { toast } from "sonner";
import { loadBottle } from "@/api";
import { useUnits } from "@/hooks/useUnits";
import type { Ingredient } from "@/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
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
 * Deliberately not stock-keeping. There is no level, no depletion and no
 * purchase history, because the question being answered is "what did that
 * party cost", not "what is in the store room".
 */
export default function BottleDialog({
  ingredient,
  onClose,
  onSaved,
}: {
  ingredient: Ingredient;
  onClose: () => void;
  onSaved?: () => void;
}) {
  const units = useUnits();
  const [size, setSize] = useState(ingredient.bottle_ml ? String(ingredient.bottle_ml) : "750");
  const [cost, setCost] = useState(ingredient.bottle_cost ? String(ingredient.bottle_cost) : "");
  const [busy, setBusy] = useState(false);

  const ml = Number(size);
  const price = Number(cost);
  const perPour = ml > 0 && price > 0 ? (price / ml) * 44 : null;

  const save = async () => {
    setBusy(true);
    try {
      await loadBottle(ingredient.id, { bottle_ml: ml || 0, bottle_cost: price || 0 });
      toast.success(`${ingredient.name} priced`);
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
          </p>
          <div className="flex gap-3">
            <label className="block flex-1 space-y-1">
              <span className="text-sm font-medium">Bottle (ml)</span>
              <Input
                type="number"
                inputMode="decimal"
                min={0}
                autoFocus
                value={size}
                onChange={(e) => setSize(e.target.value)}
              />
            </label>
            <label className="block flex-1 space-y-1">
              <span className="text-sm font-medium">Cost ({units.currency})</span>
              <Input
                type="number"
                inputMode="decimal"
                min={0}
                step="0.01"
                value={cost}
                placeholder="not priced"
                onChange={(e) => setCost(e.target.value)}
              />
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
