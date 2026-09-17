import { useState } from "react";
import { toast } from "sonner";
import { refillContainer } from "@/api";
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
 * What has gone into this vessel.
 *
 * Two acts, one dialog, and the difference is which half somebody fills in.
 *
 * A bottle put on a pump is a full bottle at the catalogue price — one press,
 * nothing typed. That is the everyday case and it is what the counter starts
 * on.
 *
 * Cartons poured into a jug is the other. The cartons are not rows anywhere:
 * this bar tags its jugs and not its bottles, so a carton *is* the
 * ingredient's bottle size and price, and three of them is a multiplication
 * done here rather than three rows to reconcile.
 *
 * The arithmetic is shown rather than implied, for the top-up especially: what
 * is left is a counted number rather than a measured one, so blending against
 * it inherits whatever drift is in the count. Better seen than explained.
 */
export default function FillDialog({
  vessel,
  ingredient,
  onClose,
  onFilled,
}: {
  vessel: Container;
  /** What the pump holds, for the catalogue bottle size and price. */
  ingredient?: Ingredient | null;
  onClose: () => void;
  onFilled?: () => void;
}) {
  const units = useUnits();
  const bottleMl = ingredient?.bottle_ml || 0;
  const bottleCost = ingredient?.bottle_cost || 0;
  const canCount = bottleMl > 0;

  // Counting bottles where the catalogue knows what one is, and a plain volume
  // where it does not. An ingredient nobody has priced has no unit to count.
  const [byCount, setByCount] = useState(canCount);
  const [count, setCount] = useState("1");
  const [volume, setVolume] = useState(String(vessel.capacity_ml || 0));
  const [cost, setCost] = useState(String(vessel.cost || bottleCost || ""));
  const [topUp, setTopUp] = useState(false);
  const [busy, setBusy] = useState(false);

  const units_in = Math.max(0, Number(count) || 0);
  const wentIn = byCount ? units_in * bottleMl : Math.max(0, Number(volume) || 0);
  const paid = byCount ? units_in * bottleCost : Math.max(0, Number(cost) || 0);

  const left = topUp ? vessel.remaining_ml || 0 : 0;
  // What a millilitre of what is already in there is worth, so a top-up can
  // say what the jug ends up holding and what it ends up worth.
  const leftWorth =
    vessel.filled_ml > 0 && vessel.cost > 0 ? (vessel.cost / vessel.filled_ml) * left : 0;
  const endsAt = wentIn + left;
  const endsWorth = paid + leftWorth;
  const over = vessel.capacity_ml > 0 && endsAt > vessel.capacity_ml;

  const save = async () => {
    setBusy(true);
    try {
      await refillContainer(vessel.id, {
        volume_ml: wentIn,
        cost: paid,
        top_up: topUp,
      });
      toast.success(`${vessel.label || "That vessel"} is filled`);
      onFilled?.();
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
          <AlertDialogTitle>What went into {vessel.label || "this one"}?</AlertDialogTitle>
        </AlertDialogHeader>

        <div className="space-y-4">
          <p className="text-muted-foreground text-sm">
            {vessel.ingredient_name || "Nothing named"} ·{" "}
            {vessel.capacity_ml > 0 ? `holds ${units.volume(vessel.capacity_ml)}` : "no size set"}
            {vessel.remaining_ml > 0 && ` · ${units.volume(vessel.remaining_ml)} left`}
          </p>

          {canCount && (
            <div className="flex gap-2">
              <Button
                size="sm"
                variant={byCount ? "default" : "secondary"}
                onClick={() => setByCount(true)}
              >
                Count bottles
              </Button>
              <Button
                size="sm"
                variant={byCount ? "secondary" : "default"}
                onClick={() => setByCount(false)}
              >
                Type an amount
              </Button>
            </div>
          )}

          {byCount ? (
            <label className="block space-y-1">
              <span className="text-sm font-medium">How many went in</span>
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  value={count}
                  className="w-20"
                  onChange={(e) => setCount(e.target.value)}
                />
                <span className="text-muted-foreground text-sm">
                  × {units.volume(bottleMl)}
                  {bottleCost > 0 && ` @ ${units.money(bottleCost)}`}
                </span>
              </div>
              {bottleCost === 0 && (
                <span className="text-muted-foreground block text-xs">
                  Nobody has priced {ingredient?.name || "this"}, so the fill goes in unpriced.
                  Price it on the Ingredients page and the drinks out of this start costing
                  something.
                </span>
              )}
            </label>
          ) : (
            <div className="flex gap-3">
              <label className="block flex-1 space-y-1">
                <span className="text-sm font-medium">How much went in</span>
                <VolumeInput
                  value={Number(volume) || 0}
                  onCommit={(ml: number) => setVolume(String(ml))}
                />
              </label>
              <label className="block flex-1 space-y-1">
                <span className="text-sm font-medium">What it cost</span>
                <Input
                  type="number"
                  inputMode="decimal"
                  min={0}
                  step="0.01"
                  value={cost}
                  onChange={(e) => setCost(e.target.value)}
                />
              </label>
            </div>
          )}

          {vessel.remaining_ml > 0 && (
            <div className="flex gap-2">
              <Button
                size="sm"
                variant={topUp ? "secondary" : "default"}
                onClick={() => setTopUp(false)}
              >
                Replaces what is in it
              </Button>
              <Button
                size="sm"
                variant={topUp ? "default" : "secondary"}
                onClick={() => setTopUp(true)}
              >
                Adds to it
              </Button>
            </div>
          )}

          {/* The arithmetic, shown. A top-up blends against a counted number
              rather than a measured one, and seeing the sum is the honest way
              to say so. */}
          <div className="bg-card rounded-md border border-dashed px-3 py-2 text-sm">
            <div className="flex justify-between gap-4">
              <span className="text-muted-foreground">Ends up holding</span>
              <span className="font-medium tabular-nums">{units.volume(endsAt)}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-muted-foreground">Worth</span>
              <span className="font-medium tabular-nums">
                {endsWorth > 0 ? units.money(endsWorth) : "unpriced"}
              </span>
            </div>
            {endsAt > 0 && endsWorth > 0 && (
              <div className="flex justify-between gap-4">
                <span className="text-muted-foreground">A standard pour costs</span>
                <span className="font-medium tabular-nums">
                  {units.money((endsWorth / endsAt) * 44)}
                </span>
              </div>
            )}
          </div>

          {over && (
            <p className="text-muted-foreground bg-card rounded-md border border-dashed px-3 py-2 text-xs">
              That is more than {vessel.label || "this one"} holds (
              {units.volume(vessel.capacity_ml)}
              ). Saved anyway — the machine counts down from what you say went in, and a jug it
              thinks is overfull is a smaller problem than one it thinks is empty.
            </p>
          )}
        </div>

        <AlertDialogFooter>
          <AlertDialogCancel onClick={onClose}>Cancel</AlertDialogCancel>
          <Button onClick={() => void save()} disabled={busy || endsAt <= 0}>
            {busy ? "Saving..." : "That went in"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
