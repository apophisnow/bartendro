import { useEffect, useState } from "react";
import { toast } from "sonner";
import type { Ingredient } from "@/types";
import { createGlass, loadBottle, refillContainer, watchScans } from "@/api";
import { useUnits } from "@/hooks/useUnits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import VolumeInput from "@/components/VolumeInput";
import IngredientSelect from "@/components/IngredientSelect";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";

/**
 * A bottle arriving, entered onto the shelf rather than onto a pump.
 *
 * This is where a new bottle comes from now. It used to be a button on the
 * bottle already standing on pump 3, which read as that bottle becoming a
 * different one -- and a bottle does not do that. The jug on pump 3 is the
 * same jug however many times it is refilled out of a different one; what is
 * new is a *vessel*, and a new vessel belongs where vessels are.
 *
 * **A tag, always.** The shelf is for a bottle you can put down and find
 * again, and that is the whole of what a tag buys: an untagged one's identity
 * is the pump it stands on, so on no pump it is a row nobody can point at.
 * The button that opens this is only offered where the bar tags its bottles.
 *
 * The reader is live while it is open, because the tag is on the thing in
 * their hand and holding it against the machine is easier than reading ten
 * hex digits off it. Typing still works, for a bar entering a crate from a
 * laptop in another room.
 *
 * It fills what it makes. A bottle being entered is a bottle somebody is
 * holding, and an empty one is not a thing anybody carries to the machine --
 * so the price is stamped on at the catalogue's rate, in the same act, and
 * the shelf row says how much is in it rather than "never filled".
 */
export default function NewBottleDialog({
  ingredients,
  onClose,
  onSaved,
}: {
  ingredients: Ingredient[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const units = useUnits();
  const [uid, setUid] = useState("");
  const [label, setLabel] = useState("");
  const [ingredientId, setIngredientId] = useState(0);
  const [size, setSize] = useState("750");
  const [cost, setCost] = useState("");
  const [busy, setBusy] = useState(false);

  const holds = ingredients.find((i) => i.id === ingredientId);

  // The catalogue leads once somebody says what it is: a bar that has priced
  // gin before is entering another of the same bottle nine times in ten, and
  // the tenth types over it.
  //
  // Adjusted during render rather than in an effect, which is the same shape
  // `VesselDialog` uses and the one React documents for a value that follows
  // another. An effect would render once with last ingredient's price on
  // screen and then again with this one's.
  const [seededFor, setSeededFor] = useState(0);
  if (holds && seededFor !== holds.id) {
    setSeededFor(holds.id);
    setSize(holds.bottle_ml ? String(holds.bottle_ml) : "750");
    setCost(holds.bottle_cost ? String(holds.bottle_cost) : "");
  }

  // A tap fills the box rather than submitting, so the tag can be read before
  // the rest is decided and nothing is entered by waving a bottle past.
  useEffect(() => watchScans((scanned) => setUid(scanned)), []);

  const ml = Number(size);
  const price = Number(cost);
  const perPour = ml > 0 && price > 0 ? (price / ml) * 44 : null;

  const save = async () => {
    setBusy(true);
    try {
      // The catalogue first, then the vessel, then the fill -- because the
      // fill prices itself from the catalogue. There is no way to type a
      // price onto a vessel and no need for one.
      if (ingredientId) {
        await loadBottle(ingredientId, { bottle_ml: ml || 0, bottle_cost: price || 0 });
      }
      const made = await createGlass({
        nfc_uid: uid.trim(),
        label: label.trim(),
        ingredient_id: ingredientId,
        capacity_ml: ml || null,
      });
      await refillContainer(made.id);
      toast.success(`${holds?.name || "It"} is on the shelf`);
      onSaved();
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
          <AlertDialogTitle>A bottle for the shelf</AlertDialogTitle>
        </AlertDialogHeader>
        <div className="space-y-4">
          <label className="block space-y-1">
            <span className="text-sm font-medium">Tag</span>
            <Input
              value={uid}
              placeholder="hold it against the reader"
              aria-label="The tag on the bottle"
              onChange={(e) => setUid(e.target.value)}
            />
          </label>

          {/* What is written on it, if anything. Optional, and worth offering:
              without one the shelf calls a bottle by its tag, which is how
              the machine tells two identical bottles apart and almost never
              how a person does. "gin 2" is. */}
          <label className="block space-y-1">
            <span className="text-sm font-medium">Written on it</span>
            <Input
              value={label}
              placeholder="optional — “gin 2”, “the big jug”"
              aria-label="What is written on the bottle"
              onChange={(e) => setLabel(e.target.value)}
            />
          </label>

          <label className="block space-y-1">
            <span className="text-sm font-medium">Holding</span>
            <IngredientSelect
              list={ingredients}
              value={ingredientId}
              aria-label="What is in the bottle"
              onChange={setIngredientId}
            />
          </label>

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

          {perPour !== null && (
            <p className="text-sm text-muted-foreground">
              About {units.money(perPour)} per {units.volume(44)} measure.
            </p>
          )}
        </div>
        <AlertDialogFooter>
          <AlertDialogCancel onClick={onClose}>Cancel</AlertDialogCancel>
          {/* A tag and something in it. Without the first there is nothing to
              find it by; without the second it is a glass, which is entered
              on the glassware page. */}
          <Button disabled={busy || !uid.trim() || !ingredientId} onClick={() => void save()}>
            Put it on the shelf
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
