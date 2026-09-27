import { useEffect, useState } from "react";
import { toast } from "sonner";
import type { Ingredient } from "@/types";
import { createVessels, loadBottle, watchScans } from "@/api";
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
 * **A tag if there is one.** It used to be required, on the argument that an
 * untagged bottle's identity is the pump it stands on -- so on no pump it was
 * a row nobody could point at. That stopped being true when a bottle taken
 * off a pump started going to the shelf instead of being retired. A tag is
 * now what it says on the sticker: how to find *that* bottle by tapping it.
 *
 * The reader is live while it is open, because the tag is on the thing in
 * their hand and holding it against the machine is easier than reading ten
 * hex digits off it. Typing still works, for a bar entering a crate from a
 * laptop in another room.
 *
 * **How many** is the other half of a crate. Six bottles is six rows, because
 * six is what is standing in the cupboard and two of them will be half empty
 * by Sunday -- the shelf folds them back into one line with a count, which is
 * a thing the screen does and not a thing the machine believes. See
 * `shelfGroups`. A tag puts the number back to one: a tag names one bottle.
 *
 * It fills what it makes. A bottle being entered is a bottle somebody is
 * holding, and an empty one is not a thing anybody carries to the machine --
 * so the price is stamped on at the catalogue's rate, in the same act, and
 * the shelf row says how much is in it rather than "never filled".
 */
export default function NewBottleDialog({
  ingredients,
  tagsOn,
  onClose,
  onSaved,
}: {
  ingredients: Ingredient[];
  /** Whether this bar tags its bottles, which is whether to ask for one. */
  tagsOn: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const units = useUnits();
  const [uid, setUid] = useState("");
  const [label, setLabel] = useState("");
  const [ingredientId, setIngredientId] = useState(0);
  const [size, setSize] = useState("750");
  const [cost, setCost] = useState("");
  const [count, setCount] = useState(1);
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
  useEffect(() => watchScans((scanned) => setUid(scanned), "staff"), []);

  // A tag names one bottle, so holding one against the reader while the box
  // says six is a contradiction the server refuses. Settled here instead, in
  // render rather than in an effect: the number goes back to one the moment a
  // tag arrives, and the field disables itself so it reads as a consequence
  // rather than as the machine losing what was typed.
  const tagged = uid.trim() !== "";
  if (tagged && count !== 1) setCount(1);

  const ml = Number(size);
  const price = Number(cost);
  const perPour = ml > 0 && price > 0 ? (price / ml) * 44 : null;

  const save = async () => {
    setBusy(true);
    try {
      // The catalogue before the bottles, because the fill prices itself from
      // the catalogue. There is no way to type a price onto a vessel and no
      // need for one.
      if (ingredientId) {
        await loadBottle(ingredientId, { bottle_ml: ml || 0, bottle_cost: price || 0 });
      }
      // The catalogue first, then the bottles, and the fill in with them --
      // one request for the case rather than one per bottle plus one per
      // fill, so six of them is all or none rather than four and an error.
      await createVessels({
        nfc_uid: uid.trim(),
        label: label.trim(),
        ingredient_id: ingredientId,
        capacity_ml: ml || null,
        count,
        fill: true,
      });
      toast.success(
        count > 1
          ? `${count} bottles of ${holds?.name || "it"} are on the shelf`
          : `${holds?.name || "It"} is on the shelf`
      );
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
          {/* Only where the bar tags its bottles. Everywhere else it is a
              field that can only be left empty, sitting at the top of the
              form that stocks the machine. */}
          {tagsOn && (
            <label className="block space-y-1">
              <span className="text-sm font-medium">Tag</span>
              <Input
                value={uid}
                placeholder="optional — hold it against the reader"
                aria-label="The tag on the bottle"
                onChange={(e) => setUid(e.target.value)}
              />
            </label>
          )}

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
            {/* A case, entered once. Disabled rather than hidden while a tag
                is in the box above: the reason it cannot be six is the tag,
                and a field that vanishes does not say that. */}
            <label className="block w-24 shrink-0 space-y-1">
              <span className="text-sm font-medium">How many</span>
              <Input
                type="number"
                inputMode="numeric"
                min={1}
                max={99}
                value={count}
                disabled={tagged}
                title={tagged ? "A tag is on one bottle" : undefined}
                aria-label="How many of this bottle"
                onChange={(e) => setCount(Math.min(99, Math.max(1, Number(e.target.value) || 1)))}
              />
            </label>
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
              About {units.money(perPour)} per {units.volume(44)} measure
              {/* What the case cost, which is the number somebody is holding
                  a receipt for. Only worth saying when there is more than one
                  of them; for a single bottle it is the box above again. */}
              {count > 1 && (
                <>
                  {" "}
                  · {units.money(price * count)} for the {count}
                </>
              )}
              .
            </p>
          )}
        </div>
        <AlertDialogFooter>
          <AlertDialogCancel onClick={onClose}>Cancel</AlertDialogCancel>
          {/* Something in it, and that is the whole gate. A bottle holding
              nothing is a glass, which is entered on the glassware page. The
              tag used to be required too; it is now what it says on the
              sticker, which is how to find this one by tapping it. */}
          <Button disabled={busy || !ingredientId} onClick={() => void save()}>
            {count > 1 ? `Put ${count} on the shelf` : "Put it on the shelf"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
