import { useState } from "react";
import { toast } from "sonner";
import { refillContainer } from "@/api";
import { useUnits } from "@/hooks/useUnits";
import type { Vessel, Ingredient } from "@/types";
import { Button } from "@/components/ui/button";
import VolumeInput from "@/components/VolumeInput";
import { pricePerMl, stampedRate } from "@/lib/vessels";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";

/**
 * How much went in, for the time it was not a full one.
 *
 * Two litres of juice into a four-litre jug, because two litres is what there
 * was. The ordinary press says "it is full now" and needs no dialog at all;
 * this is the button beside it, and the only question it asks is the one the
 * machine genuinely cannot work out.
 *
 * It matters because of what the alternatives do. Pressing the full one over a
 * half-filled jug records two litres that are not there, and the low warning
 * then comes two litres late -- the warning being the entire reason the
 * machine counts at all, with the level sensors off. Pressing nothing leaves
 * the count where it was, which after the jug ran dry is nearly zero, and a
 * pump reading empty drops its ingredient off the menu while two litres of it
 * stand on the machine.
 *
 * "How much went in" rather than "how much is in it": people know what they
 * poured, not what a jug contains. So it adds to what is already counted, and
 * the sum is shown rather than implied -- the number it adds to is counted
 * rather than measured, and seeing it is the honest way to say so.
 *
 * Nothing about price is asked. It is the ingredient's rate times the amount,
 * and what is already in there keeps the rate it was stamped with, so a
 * part fill of something re-priced since is genuinely a blend of two.
 */
export default function PartialFillDialog({
  vessel,
  ingredient,
  onClose,
  onFilled,
}: {
  vessel: Vessel;
  /** What the pump holds, for the catalogue rate. */
  ingredient?: Ingredient | null;
  onClose: () => void;
  onFilled?: () => void;
}) {
  const units = useUnits();
  const left = vessel.remaining_ml || 0;
  const room = Math.max(0, (vessel.capacity_ml || 0) - left);
  const [volume, setVolume] = useState(String(Math.round(room)));
  const [busy, setBusy] = useState(false);

  const wentIn = Math.max(0, Number(volume) || 0);
  const endsAt = left + wentIn;
  const over = !!vessel.capacity_ml && endsAt > vessel.capacity_ml;

  const perMl = pricePerMl(ingredient);
  const worth = (perMl === null ? 0 : wentIn * perMl) + (stampedRate(vessel) ?? 0) * left;

  const save = async () => {
    setBusy(true);
    try {
      await refillContainer(vessel.id, { volume_ml: wentIn, top_up: true });
      toast.success(`${units.bottle(wentIn)} into ${vessel.label || "that bottle"}`);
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
          <AlertDialogTitle>How much went into {vessel.label || "this one"}?</AlertDialogTitle>
        </AlertDialogHeader>

        <div className="space-y-4">
          <p className="text-muted-foreground text-sm">
            {vessel.ingredient_name || "Nothing named"} ·{" "}
            {vessel.capacity_ml ? `holds ${units.bottle(vessel.capacity_ml)}` : "no size set"}
            {left > 0 && ` · ${units.bottle(left)} already in it`}
          </p>

          <label className="block space-y-1">
            <span className="text-sm font-medium">How much goes in</span>
            {/* Named now that it is forced metric. It followed the bar's unit
                before and needed no label, an oz box on an oz machine; a box
                that reads in millilitres whatever the bar reads has to say so.
                Beside the input in muted text, with the aria-label carrying
                it, which is what every other number field here does. */}
            <div className="flex items-center gap-2">
              <VolumeInput
                alwaysMl
                value={wentIn}
                aria-label="How much goes in, in ml"
                onCommit={(ml: number) => setVolume(String(ml))}
              />
              <span className="text-xs text-muted-foreground">ml</span>
            </div>
            <span className="text-muted-foreground block text-xs">
              {perMl === null
                ? `Nobody has priced ${ingredient?.name || "this"}, so it goes in unpriced.`
                : `${units.money(perMl * 1000)} a litre, from the catalogue.`}
            </span>
          </label>

          {/* The sum, shown. It adds to a counted number rather than a measured
              one, and seeing what that lands on is the honest way to say so. */}
          <div className="bg-card rounded-md border border-dashed px-3 py-2 text-sm">
            <div className="flex justify-between gap-4">
              <span className="text-muted-foreground">Ends up holding</span>
              <span className="font-medium tabular-nums">
                {units.bottle(endsAt)}
                {!!vessel.capacity_ml && ` of ${units.bottle(vessel.capacity_ml)}`}
              </span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-muted-foreground">Worth</span>
              <span className="font-medium tabular-nums">
                {worth > 0 ? units.money(worth) : "unpriced"}
              </span>
            </div>
          </div>

          {over && (
            <p className="text-destructive bg-card rounded-md border border-dashed px-3 py-2 text-xs">
              That is more than {vessel.label || "this one"} holds. A vessel recorded as holding
              more than it does makes every figure drawn from it wrong — what is left, how full it
              reads, what a pour out of it costs — and none of them say why.
            </p>
          )}
        </div>

        <AlertDialogFooter>
          <AlertDialogCancel onClick={onClose}>Cancel</AlertDialogCancel>
          <Button onClick={() => void save()} disabled={busy || wentIn <= 0 || over}>
            {busy ? "Filling..." : "That much went in"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
