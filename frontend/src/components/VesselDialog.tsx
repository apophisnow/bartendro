import { useState } from "react";
import type { Vessel, VesselType, Ingredient } from "@/types";
import { useUnits } from "@/hooks/useUnits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import VolumeInput from "@/components/VolumeInput";
import ShapeSelect from "@/components/ShapeSelect";
import IngredientSelect from "@/components/IngredientSelect";
import { filledAgo, percentFull, stampedRate, vesselNames } from "@/lib/vessels";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";

/**
 * Everything about the vessel standing on a pump, asked for.
 *
 * Off the card and behind the icon, because almost none of it is what the
 * dispensers page is for. Stocking the machine asks two questions -- what is
 * in this pump and how much is left -- and the card answers both in a line.
 * The tag number, the shape, the thresholds and what a pour costs are all
 * real, all occasionally wanted, and were crowding out the two that matter:
 * five facts in one grey paragraph read as none.
 *
 * A dialog rather than a page of its own for the same reason `ShapeDialog` is
 * one. The vessel is identified by the pump it is standing on, so the way to
 * reach this is from the pump -- a list of vessels keyed by tag was the thing
 * this replaced, and nobody knows a jug by its tag.
 */
export default function VesselDialog({
  vessel,
  shapes,
  ingredients,
  onSetLevels,
  onSetShape,
  onSetSize,
  onPriceBottle,
  onSetIngredient,
  onShapesChanged,
  onTakeOff,
  onRetire,
  onClose,
}: {
  vessel: Vessel;
  shapes: VesselType[];
  /** The catalogue, for saying what this jug has been turned over to. */
  ingredients: Ingredient[];
  /** Where this one reads low and empty. 0 on either goes back to the house rule. */
  onSetLevels: (levels: { low_ml: number; out_ml: number }) => Promise<unknown>;
  /** What shape of thing it is, which fills in any figure nobody has given. */
  onSetShape: (typeId: number) => Promise<unknown>;
  /** How big this one is. Null unmeasures it, which stops the counting. */
  onSetSize: (capacityMl: number | null) => Promise<unknown>;
  /** What a shop bottle of what it holds costs. The catalogue's, not the
      jug's -- every fill is priced from it. */
  onPriceBottle: (bottle: { bottle_ml: number; bottle_cost: number }) => Promise<unknown>;
  /** What it holds now. Re-prices it, and the pump follows. */
  onSetIngredient: (ingredientId: number) => Promise<unknown>;
  onShapesChanged: () => void;
  /** Off the pump, onto the shelf, still holding whatever is in it. */
  onTakeOff: () => Promise<unknown>;
  /** Out of use for good, which is a different thing and now says so. */
  onRetire: () => Promise<unknown>;
  onClose: () => void;
}) {
  const units = useUnits();
  const [draft, setDraft] = useState({ low_ml: vessel.low_ml, out_ml: vessel.out_ml });
  const [stored, setStored] = useState({ low_ml: vessel.low_ml, out_ml: vessel.out_ml });
  const [busy, setBusy] = useState(false);

  // Naming a shape stamps its figures onto a vessel that had none, so the
  // boxes have to follow what that did rather than sit there still blank.
  // Against the stored figures and not the object, so an unrelated read-back
  // does not wipe a number somebody is halfway through typing.
  if (stored.low_ml !== vessel.low_ml || stored.out_ml !== vessel.out_ml) {
    setStored({ low_ml: vessel.low_ml, out_ml: vessel.out_ml });
    setDraft({ low_ml: vessel.low_ml, out_ml: vessel.out_ml });
  }

  const holds = ingredients.find((i) => i.id === vessel.ingredient_id);
  const [bottleMl, setBottleMl] = useState(holds?.bottle_ml || 0);
  const [bottleCost, setBottleCost] = useState(String(holds?.bottle_cost || ""));
  const perPour =
    Number(bottleMl) > 0 && Number(bottleCost) > 0
      ? (Number(bottleCost) / Number(bottleMl)) * 44
      : null;

  const { lead, trail } = vesselNames(vessel);
  const full = percentFull(vessel);
  const rate = stampedRate(vessel);

  const commit = async (run: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await run();
    } finally {
      setBusy(false);
    }
  };

  return (
    <AlertDialog open onOpenChange={(open) => !open && onClose()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{lead}</AlertDialogTitle>
        </AlertDialogHeader>
        <div className="space-y-4">
          {/* Where it is standing, first: it is the only thing here that says
              which physical jug this dialog is about. The tag is how the
              machine tells two identical jars apart and comes after. */}
          <p className="text-xs text-muted-foreground">
            {vessel.dispenser_id ? `On dispenser ${vessel.dispenser_id}` : "Not on a pump"}
            {trail && <> · tagged {trail}</>}
          </p>

          <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
            <div>
              <dt className="text-xs text-muted-foreground">Left</dt>
              <dd>
                {/* A size with no fill has nothing to report as left, and
                    "0 of 828 ml" reads as empty rather than as unanswered. */}
                {!vessel.capacity_ml
                  ? "Nobody has said how big it is"
                  : full === null
                    ? `Never filled — it holds ${units.bottle(vessel.capacity_ml)}`
                    : `${units.bottle(vessel.remaining_ml)} of ${units.bottle(vessel.capacity_ml)}`}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Last filled</dt>
              <dd>{filledAgo(vessel.filled_at)}</dd>
            </div>
            {/* What a pour out of this one costs, at the rate it was filled at
                rather than tonight's catalogue price -- see `stampedRate`. */}
            {rate !== null && (
              <div>
                <dt className="text-xs text-muted-foreground">A pour costs</dt>
                <dd>{units.money(rate * 44)}</dd>
              </div>
            )}
            {vessel.filled_ml > 0 && (
              <div>
                <dt className="text-xs text-muted-foreground">Went in</dt>
                <dd>{units.bottle(vessel.filled_ml)}</dd>
              </div>
            )}
          </dl>

          {/* What it holds, and the only place it can be said for a tagged
              vessel. The dispensers page will not repurpose one from the pump
              -- that is how a jug of vodka came to be called water while it
              was still full of vodka -- so the act happens here, where the
              thing being repurposed is what the screen is about.

              Re-prices it as it goes. A stamp taken when the jug was filled
              with vodka describes vodka, and keeping it over water is not a
              stale figure but somebody else's. */}
          <label className="block space-y-1">
            <span className="text-sm font-medium">Holding</span>
            <IngredientSelect
              list={ingredients}
              value={vessel.ingredient_id}
              aria-label="What this bottle holds"
              onChange={(id) => void commit(() => onSetIngredient(id))}
            />
          </label>

          {/* How big this one is, which had nowhere to be said.
              *New bottle* set it as a side effect of pricing a bottle, and
              that conflates two numbers which are the same only when the
              vessel *is* the bottle: a 750 ml bottle decanted into an 828 ml
              jug leaves the jug 828. Blank unmeasures it and stops the
              counting, which is the only way to take a size back off. */}
          <label className="block space-y-1">
            <span className="text-sm font-medium">Size</span>
            <div className="flex items-center gap-2">
              <VolumeInput
                min={0}
                alwaysMl
                value={vessel.capacity_ml ?? 0}
                className="w-28"
                aria-label="How big it is, in ml"
                onCommit={(ml) => void commit(() => onSetSize(ml || null))}
              />
              <span className="text-xs text-muted-foreground">
                {vessel.capacity_ml ? "ml" : "not measured"}
              </span>
            </div>
          </label>

          {/* A shape's figures are stamped on where this jug has none of its
              own; a size somebody measured is left alone. */}
          <label className="block space-y-1">
            <span className="text-sm font-medium">Shape</span>
            <ShapeSelect
              inMl
              shapes={shapes}
              value={vessel.type_id}
              aria-label="Shape of this bottle"
              onChange={(typeId) => void commit(() => onSetShape(typeId))}
              onCreated={onShapesChanged}
            />
          </label>

          <div className="flex flex-wrap items-end gap-3">
            <label className="space-y-1">
              <span className="block text-sm font-medium">Low at</span>
              <div className="flex items-center gap-2">
                <VolumeInput
                  min={0}
                  alwaysMl
                  value={draft.low_ml}
                  className="w-24"
                  aria-label="Low at, in ml"
                  onCommit={(ml) => setDraft({ ...draft, low_ml: ml })}
                />
                <span className="text-xs text-muted-foreground">ml</span>
              </div>
            </label>
            <label className="space-y-1">
              <span className="block text-sm font-medium">Empty at</span>
              <div className="flex items-center gap-2">
                <VolumeInput
                  min={0}
                  alwaysMl
                  value={draft.out_ml}
                  className="w-24"
                  aria-label="Empty at, in ml"
                  onCommit={(ml) => setDraft({ ...draft, out_ml: ml })}
                />
                <span className="text-xs text-muted-foreground">ml</span>
              </div>
            </label>
            <Button size="sm" disabled={busy} onClick={() => void commit(() => onSetLevels(draft))}>
              Save
            </Button>
          </div>

          {/* The gotcha the labels cannot carry: zero is not "warn me when
              there is nothing left". The figures in force come with it, since
              a blank box otherwise says nothing about what will happen --
              worked out on the machine, so this is the real answer rather
              than a second opinion. */}
          {/* The figures in force come with it, since a blank box otherwise
              says nothing about what will happen -- and both are null for a
              bottle nobody has measured, where the low figure would be a
              fraction of a capacity there is not one of. Nothing is tracking
              its level, so there is no answer to give and none is invented. */}
          <p className="text-xs text-muted-foreground">
            0 goes back to the house rule. Empty is the dregs a pump cannot reach, so a bottle is
            called out while there is still a little in it.
            {vessel.low_at_ml !== null && vessel.out_at_ml !== null && (
              <>
                {" "}
                In force now: low at {units.bottle(vessel.low_at_ml)}, empty at{" "}
                {units.bottle(vessel.out_at_ml)}.
              </>
            )}
          </p>

          {/* What a bought bottle of this holds and costs, which is where the
              figure above comes from -- a fill takes the catalogue's rate and
              stamps it on, so this is the number that decides what the next
              pour is worth.

              Its own section, under the ingredient's name, because it is the
              one thing in this dialog that is *not* about the jug. Two
              vessels of the same gin share it; correcting it here corrects it
              everywhere, and leaves every fill already stamped alone.

              Where "New bottle" used to live. That button also set the jug's
              own size to the bottle's, which is right only when the vessel is
              the bottle -- a 750 ml bottle decanted into an 828 ml jug leaves
              the jug 828. The two numbers are separate here. */}
          {holds && (
            <div className="space-y-2 border-t pt-3">
              <span className="text-sm font-medium">A bottle of {holds.name}</span>
              <div className="flex flex-wrap items-end gap-3">
                <label className="space-y-1">
                  <span className="block text-xs text-muted-foreground">Holds</span>
                  <div className="flex items-center gap-2">
                    {/* Millilitres whatever the bar reads: the size of a
                        bought bottle is a number off its label. */}
                    <VolumeInput
                      min={0}
                      alwaysMl
                      value={bottleMl}
                      className="w-24"
                      aria-label="A bottle holds, in ml"
                      onCommit={setBottleMl}
                    />
                    <span className="text-xs text-muted-foreground">ml</span>
                  </div>
                </label>
                <label className="space-y-1">
                  <span className="block text-xs text-muted-foreground">Costs</span>
                  <div className="flex items-center gap-2">
                    <Input
                      type="number"
                      inputMode="decimal"
                      min={0}
                      step="0.01"
                      className="w-24"
                      value={bottleCost}
                      placeholder="not priced"
                      aria-label={`A bottle costs, in ${units.currency}`}
                      onChange={(e) => setBottleCost(e.target.value)}
                    />
                    <span className="text-xs text-muted-foreground">{units.currency}</span>
                  </div>
                </label>
                <Button
                  size="sm"
                  disabled={busy}
                  onClick={() =>
                    void commit(() =>
                      onPriceBottle({
                        bottle_ml: Number(bottleMl) || 0,
                        bottle_cost: Number(bottleCost) || 0,
                      })
                    )
                  }
                >
                  Save
                </Button>
              </div>
              {/* The figure anybody actually wants out of the two above. A
                  price per millilitre is not something a person can picture. */}
              {perPour !== null && (
                <p className="text-xs text-muted-foreground">
                  About {units.money(perPour)} per {units.volume(44)} measure, from the next fill
                  on. What is in it now keeps the price it was filled at.
                </p>
              )}
            </div>
          )}

          {/* Two buttons, because they were one and it meant the destructive
              one. "Take it off" used to retire the vessel -- tag freed, count
              zeroed, out of use -- so a jug coming off the pump for an hour
              had nowhere to be, and the only way to put it down was to throw
              it away. What a bar actually does is put it on the shelf. */}
          <div className="space-y-3 border-t pt-3">
            {vessel.dispenser_id > 0 && (
              <div>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => void commit(onTakeOff)}
                >
                  Take it off
                </Button>
                <span className="ml-3 text-xs text-muted-foreground">
                  Onto the shelf, still holding {units.bottle(vessel.remaining_ml)}. Tap it back on
                  when it goes back.
                </span>
              </div>
            )}
            <div>
              <Button
                size="sm"
                variant="outline"
                disabled={busy}
                onClick={() => void commit(onRetire)}
              >
                Out of use
              </Button>
              <span className="ml-3 text-xs text-muted-foreground">
                It broke or it went in the bin. Its tag is free for the next vessel.
              </span>
            </div>
          </div>
        </div>
        <AlertDialogFooter>
          <AlertDialogCancel onClick={onClose}>Close</AlertDialogCancel>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
