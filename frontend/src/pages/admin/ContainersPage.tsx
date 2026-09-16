import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Milk, Trash2 } from "lucide-react";
import {
  listContainers,
  createContainer,
  saveContainer,
  refillContainer,
  retireContainer,
  fetchIngredients,
  watchScans,
} from "@/api";
import type { Container, Ingredient } from "@/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import VolumeInput from "@/components/VolumeInput";
import IngredientSelect from "@/components/IngredientSelect";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useUnits } from "@/hooks/useUnits";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { reparentOrphans } from "@/lib/ingredientTree";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";

/**
 * The vessels the bar puts on its pumps.
 *
 * Stocking happens on the dispensers page, where somebody is standing at the
 * machine with a bottle. This is the other half: what each vessel is, how big
 * it is, and what its contents cost — the numbers a tap has to guess at and
 * somebody behind the bar actually knows.
 *
 * Correcting a size is not a refill. How big the jug is and how much is in it
 * are different facts, and only tapping it in says the second.
 *
 * Low and empty are set here too, because both are facts about a physical
 * vessel: what a tube leaves behind depends on the shape of the bottom, and how
 * much warning is useful depends on how fast the bar gets through it.
 */
export default function ContainersPage() {
  const units = useUnits();
  const { options: display } = useDisplayOptions();
  const [containers, setContainers] = useState<Container[] | null>(null);
  const [ingredientList, setIngredientList] = useState<Ingredient[]>([]);
  const [uid, setUid] = useState("");
  const [label, setLabel] = useState("");
  const [losing, setLosing] = useState<Container | null>(null);

  const load = useCallback(() => {
    listContainers()
      .then(setContainers)
      .catch((err) => toast.error((err as Error).message));
    fetchIngredients()
      .then((rows) => setIngredientList(reparentOrphans(rows)))
      .catch(() => {
        // The catalogue is a convenience here, not the point of the page.
      });
  }, []);

  useEffect(load, [load]);

  // A tag held against the reader fills the box, so nobody types a number off
  // the side of a bottle.
  useEffect(() => watchScans(setUid), []);

  const act = async (what: () => Promise<unknown>, said: string) => {
    try {
      await what();
      toast.success(said);
      load();
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  const enter = async () => {
    if (!uid.trim()) return toast.error("Hold the bottle against the reader");
    await act(() => createContainer({ nfc_uid: uid.trim(), label: label.trim() }), "Bottle added");
    setUid("");
    setLabel("");
  };

  if (!containers) {
    return (
      <div className="flex justify-center pt-12">
        <div className="border-primary h-8 w-8 animate-spin rounded-full border-4 border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6 p-4">
      <h1 className="text-2xl font-bold">Bottles</h1>

      {!display.nfc_containers && (
        <p className="text-muted-foreground bg-card rounded-md border border-dashed px-3 py-2 text-xs">
          Tags on bottles are switched off, so nothing can be tapped in. Anything already entered is
          still here. Turn it on under Tags.
        </p>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Enter one for later</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-muted-foreground text-sm">
            For the spare in the cupboard. One tapped onto a pump on the dispensers page is entered
            as it goes, and takes what that pump is holding.
          </p>

          <label className="block space-y-1">
            <span className="text-sm font-medium">The bottle</span>
            <Input
              value={uid}
              onChange={(e) => setUid(e.target.value)}
              placeholder="Hold it against the reader"
              className="font-mono"
            />
          </label>

          <label className="block space-y-1">
            <span className="text-sm font-medium">What it says on it</span>
            <Input
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="the big jug"
            />
          </label>

          <Button className="w-full" onClick={() => void enter()}>
            Add it
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">In use</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {containers.length === 0 ? (
            <p className="text-muted-foreground text-sm">
              Nothing yet. Tap a bottle onto a pump on the dispensers page, or add one above.
            </p>
          ) : (
            containers.map((vessel) => (
              <div key={vessel.id} className="space-y-3 rounded-md border p-3">
                <div className="flex items-center gap-3">
                  <Milk className="text-muted-foreground h-5 w-5 shrink-0" aria-hidden />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">
                      {vessel.label || vessel.ingredient_name || vessel.nfc_uid}
                    </p>
                    <p className="text-muted-foreground text-xs">
                      {vessel.dispenser_id
                        ? `On dispenser ${vessel.dispenser_id}`
                        : "Not on a pump"}
                      {vessel.capacity_ml > 0 &&
                        ` — ${units.volume(vessel.remaining_ml)} of ${units.volume(
                          vessel.capacity_ml
                        )} left`}
                    </p>
                  </div>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => void act(() => refillContainer(vessel.id), "Filled up")}
                  >
                    Filled up
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Retire ${vessel.label || vessel.nfc_uid}`}
                    onClick={() => setLosing(vessel)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>

                <div className="grid gap-2 sm:grid-cols-3">
                  <label className="space-y-1">
                    <span className="text-muted-foreground text-xs">Holds</span>
                    <IngredientSelect
                      list={ingredientList}
                      value={vessel.ingredient_id}
                      onChange={(id) =>
                        void act(
                          () => saveContainer(vessel.id, { ingredient_id: id }),
                          "Saved — and the pump it is on says the same"
                        )
                      }
                      aria-label={`What bottle ${vessel.id} holds`}
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="text-muted-foreground text-xs">Full is</span>
                    <VolumeInput
                      value={vessel.capacity_ml}
                      min={0}
                      aria-label={`How much bottle ${vessel.id} holds`}
                      onCommit={(ml) =>
                        void act(() => saveContainer(vessel.id, { capacity_ml: ml }), "Saved")
                      }
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="text-muted-foreground text-xs">Cost ({units.currency})</span>
                    <Input
                      type="number"
                      min={0}
                      step="0.01"
                      defaultValue={vessel.cost || ""}
                      aria-label={`What bottle ${vessel.id} cost`}
                      onBlur={(e) => {
                        const next = Number(e.target.value) || 0;
                        if (next === vessel.cost) return;
                        void act(() => saveContainer(vessel.id, { cost: next }), "Saved");
                      }}
                    />
                  </label>
                  {/* Where this vessel is low and where it is empty. Facts
                      about the object rather than about millilitres: what a
                      tube leaves behind depends on the shape of the bottom,
                      and how much warning is useful depends on how fast the
                      bar gets through it. */}
                  <label className="space-y-1">
                    <span className="text-muted-foreground text-xs">Low at</span>
                    <VolumeInput
                      value={vessel.low_ml}
                      min={0}
                      aria-label={`Where bottle ${vessel.id} reads low`}
                      onCommit={(ml) =>
                        void act(() => saveContainer(vessel.id, { low_ml: ml }), "Saved")
                      }
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="text-muted-foreground text-xs">Empty at</span>
                    <VolumeInput
                      value={vessel.out_ml}
                      min={0}
                      aria-label={`Where bottle ${vessel.id} reads empty`}
                      onCommit={(ml) =>
                        void act(() => saveContainer(vessel.id, { out_ml: ml }), "Saved")
                      }
                    />
                  </label>
                </div>

                {(vessel.low_ml === 0 || vessel.out_ml === 0) && (
                  <p className="text-muted-foreground text-xs">
                    Zero uses the house rule — a fraction of what it holds for low, and a small
                    fixed amount for the dregs a pump cannot reach. Worth setting on a small bottle,
                    where those two collapse into each other and it goes from full to empty with no
                    warning in between.
                  </p>
                )}
              </div>
            ))
          )}
        </CardContent>
      </Card>

      <AlertDialog open={losing !== null} onOpenChange={(open) => !open && setLosing(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              Retire {losing?.label || losing?.ingredient_name || losing?.nfc_uid}?
            </AlertDialogTitle>
            <AlertDialogDescription>
              It comes off whatever pump it is on and stops answering to its tag. What it poured
              stays recorded, and the sticker can go on something else.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                if (!losing) return;
                const going = losing;
                setLosing(null);
                void act(() => retireContainer(going.id), "Out of use");
              }}
            >
              Retire it
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
