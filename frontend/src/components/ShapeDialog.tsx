import { useState } from "react";
import { toast } from "sonner";
import { createGlassType } from "@/api";
import type { VesselType } from "@/types";
import { useUnits } from "@/hooks/useUnits";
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
 * Saying what a shape of vessel is: a name, a size, and where one reads low.
 *
 * One dialog, opened from wherever a shape is being chosen, because the same
 * table serves both halves of the bar -- a mason jar is a glass when somebody
 * drinks out of it and a container when it is standing on a pump. It was two
 * forms on two pages, and they had drifted: the glassware one asked for a name
 * and a size, the bottles one also asked where the shape reads low, so a crate
 * of tumblers entered on the wrong page quietly got no thresholds at all.
 *
 * The figures are stamped onto each vessel as its tag is tapped, so they are
 * a starting point rather than a rule -- a jar with a pump that draws badly
 * can be corrected on the pump it stands on, and re-measuring a shape here
 * resizes nothing already entered.
 */
export default function ShapeDialog({
  inMl,
  onCreated,
  onClose,
}: {
  /**
   * Millilitres, because the screen that opened this is about a bottle.
   *
   * The shape itself is neutral -- the same row names a rocks glass and a
   * mason jar -- so the unit follows whoever is asking. See `ShapeSelect`.
   */
  inMl?: boolean;
  /** The shape that was just made, so a caller can select it. */
  onCreated: (shape: VesselType) => void;
  onClose: () => void;
}) {
  const units = useUnits();
  const unit = inMl ? "ml" : units.unit;
  const [draft, setDraft] = useState({ name: "", capacity_ml: 300, low_ml: 0, out_ml: 0 });
  const [busy, setBusy] = useState(false);

  const save = async () => {
    const name = draft.name.trim();
    if (!name) return toast.error("A shape needs a name");
    setBusy(true);
    try {
      const shape = await createGlassType({ ...draft, name });
      toast.success(`${name} added`);
      onCreated(shape);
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
          <AlertDialogTitle>New shape</AlertDialogTitle>
        </AlertDialogHeader>
        <div className="space-y-4">
          <p className="text-xs text-muted-foreground">
            Said once, then stamped onto each vessel as its tag is tapped. The same list the glasses
            and the bottles both use.
          </p>
          <label className="block space-y-1">
            <span className="text-sm font-medium">Name</span>
            <Input
              autoFocus
              value={draft.name}
              placeholder="Rocks, coupe, 1 L Mason..."
              aria-label="Name of the shape"
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              onKeyDown={(e) => e.key === "Enter" && void save()}
            />
          </label>
          <div className="flex flex-wrap gap-3">
            <label className="space-y-1">
              <span className="block text-sm font-medium">Holds</span>
              <div className="flex items-center gap-2">
                <VolumeInput
                  min={0}
                  alwaysMl={inMl}
                  value={draft.capacity_ml}
                  className="w-24"
                  aria-label={`Holds, in ${unit}`}
                  onCommit={(ml) => setDraft({ ...draft, capacity_ml: ml })}
                />
                <span className="text-xs text-muted-foreground">{unit}</span>
              </div>
            </label>
            <label className="space-y-1">
              <span className="block text-sm font-medium">Low at</span>
              <div className="flex items-center gap-2">
                <VolumeInput
                  min={0}
                  alwaysMl={inMl}
                  value={draft.low_ml}
                  className="w-24"
                  aria-label={`Low at, in ${unit}`}
                  onCommit={(ml) => setDraft({ ...draft, low_ml: ml })}
                />
                <span className="text-xs text-muted-foreground">{unit}</span>
              </div>
            </label>
            <label className="space-y-1">
              <span className="block text-sm font-medium">Empty at</span>
              <div className="flex items-center gap-2">
                <VolumeInput
                  min={0}
                  alwaysMl={inMl}
                  value={draft.out_ml}
                  className="w-24"
                  aria-label={`Empty at, in ${unit}`}
                  onCommit={(ml) => setDraft({ ...draft, out_ml: ml })}
                />
                <span className="text-xs text-muted-foreground">{unit}</span>
              </div>
            </label>
          </div>
          {/* Both thresholds only mean anything on a pump, and both have a
              working answer already -- which is what the blank boxes are. */}
          <p className="text-xs text-muted-foreground">
            The last two are for a shape that stands on a pump, and 0 uses the house rule: a fifth
            of what it holds, and the dregs a tube cannot reach. Worth setting on a small bottle,
            where a fifth is under the dregs and it would go from full to empty with no warning.
          </p>
        </div>
        <AlertDialogFooter>
          <AlertDialogCancel onClick={onClose}>Cancel</AlertDialogCancel>
          <Button onClick={() => void save()} disabled={busy || !draft.name.trim()}>
            {busy ? "Adding..." : "Add shape"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
