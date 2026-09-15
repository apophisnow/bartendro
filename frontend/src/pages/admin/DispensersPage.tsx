import { useState, useEffect, useCallback } from "react";
import { toast } from "sonner";
import type { DispenserInfo, Ingredient } from "@/types";
import {
  fetchDispensers,
  fetchIngredients,
  saveDispensers,
  relightDispensers,
  assignDispenserColors,
  dispenserOn,
  dispenserReverse,
  dispenserOff,
  dispenserTest,
  pourShot,
  cleanAll,
  cleanLeft,
  cleanRight,
  checkLevels,
  resetSystem,
} from "@/api";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import Thumb from "@/components/Thumb";
import { SaveStatus } from "@/components/OptionRows";
import IngredientSelect from "@/components/IngredientSelect";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useUnits } from "@/hooks/useUnits";
import BottleDialog from "@/components/BottleDialog";
import { reparentOrphans } from "@/lib/ingredientTree";

const STATUS_LABELS: Record<number, string> = {
  0: "Out",
  1: "OK",
  2: "Low",
};

export default function DispensersPage() {
  const { options: display } = useDisplayOptions();
  const units = useUnits();
  // Which bottle is being priced, if any. Here rather than on the ingredient
  // editor alone because this is the page somebody is looking at with the
  // empty bottle in their hand.
  const [pricing, setPricing] = useState<number | null>(null);
  const [dispensers, setDispensers] = useState<DispenserInfo[]>([]);
  const [ingredientList, setIngredientList] = useState<Ingredient[]>([]);
  const [loading, setLoading] = useState(true);
  // Counted, not a flag: two rows changed in quick succession each have a
  // request in flight, and the first to land must not clear the notice.
  const [inFlight, setInFlight] = useState(0);
  const [savedAt, setSavedAt] = useState(0);

  const load = () => {
    Promise.all([fetchDispensers(), fetchIngredients()])
      .then(([d, b]) => {
        setDispensers(d);
        setIngredientList(reparentOrphans(b));
      })
      .catch((err) => toast.error(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  /**
   * Assign a bottle to a dispenser and write it straight away.
   *
   * Stocking the machine is a physical act: you plug a bottle in, then say so
   * here. A save button leaves the screen disagreeing with the hardware until
   * someone remembers to press it, and what it would guard against does not
   * apply -- the endpoint updates dispensers by id, so one row can be sent on
   * its own without touching the others.
   */
  const assign = useCallback(
    async (dispenserId: number, ingredientId: number) => {
      const previous = dispensers.find((d) => d.id === dispenserId);
      if (!previous || previous.ingredient_id === ingredientId) return;

      const name = ingredientList.find((b) => b.id === ingredientId)?.name || "";
      const put = (row: DispenserInfo) =>
        setDispensers((prev) => prev.map((d) => (d.id === dispenserId ? row : d)));

      put({ ...previous, ingredient_id: ingredientId, ingredient_name: name });
      setInFlight((n) => n + 1);

      try {
        await saveDispensers([{ id: dispenserId, ingredient_id: ingredientId }]);
        setSavedAt(Date.now());
        // The machine re-reads its levels when a dispenser changes hands, so
        // the reading shown here is stale the moment it is reassigned.
        setDispensers(await fetchDispensers());
      } catch (err) {
        // Only this row goes back: another row's change may have landed while
        // this one was still in the air.
        put(previous);
        toast.error((err as Error).message);
      } finally {
        setInFlight((n) => n - 1);
      }
    },
    [dispensers, ingredientList]
  );

  /** Give a pump a colour, or clear it back to the stock animations. */
  const recolour = useCallback(
    async (dispenserId: number, led_color: string) => {
      const previous = dispensers.find((d) => d.id === dispenserId);
      if (!previous || previous.led_color === led_color) return;

      const put = (row: DispenserInfo) =>
        setDispensers((prev) => prev.map((d) => (d.id === dispenserId ? row : d)));

      put({ ...previous, led_color });
      setInFlight((n) => n + 1);
      try {
        await saveDispensers([{ id: dispenserId, led_color }]);
        setSavedAt(Date.now());
      } catch (err) {
        put(previous);
        toast.error((err as Error).message);
      } finally {
        setInFlight((n) => n - 1);
      }
    },
    [dispensers]
  );

  // These all reject with the reason now. They used to answer with a body that
  // was empty on success and carried the complaint on failure, which meant
  // reading the body to find out -- and /ws/reset, which answered "ok", was
  // read as a failure whose message was the word "ok".
  const handleAction = async (label: string, action: () => Promise<unknown>) => {
    try {
      await action();
      toast.success(label);
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  // ingredient_id -> the other dispensers holding the same thing.
  const duplicates = new Map<number, number[]>();
  for (const d of dispensers) {
    if (!d.ingredient_id) continue;
    const others = dispensers
      .filter((o) => o.id !== d.id && o.ingredient_id === d.ingredient_id)
      .map((o) => o.id)
      .sort((a, b) => a - b);
    if (others.length > 0) duplicates.set(d.ingredient_id, others);
  }

  if (loading) {
    return (
      <div className="flex justify-center pt-12">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto px-4 py-6 space-y-6">
      <h2 className="text-2xl font-bold text-center">Dispensers</h2>

      <div className="flex flex-wrap justify-center gap-2">
        <Button variant="secondary" onClick={() => handleAction("Clean started", cleanAll)}>
          Clean All
        </Button>
        {/* Half at a time, for a bar where only one sink is within reach. */}
        <Button variant="outline" onClick={() => handleAction("Cleaning left side", cleanLeft)}>
          Clean Left
        </Button>
        <Button variant="outline" onClick={() => handleAction("Cleaning right side", cleanRight)}>
          Clean Right
        </Button>
        <Button variant="ghost" onClick={() => handleAction("Levels re-checked", checkLevels)}>
          Check Levels
        </Button>
        <Button variant="secondary" onClick={() => handleAction("System reset", resetSystem)}>
          Reset
        </Button>
        {/* The colours live in the pumps' own memory, so a power cycle forgets
            them and a swapped board comes back showing someone else's. */}
        {/* Fifteen swatches picked by hand end up as fifteen shades of blue.
            Anything already chosen is kept, so pressing this after adding a
            pump fills the gap rather than reshuffling the bar. */}
        <Button
          variant="ghost"
          onClick={() =>
            handleAction("Colours assigned", async () => {
              const { assigned } = await assignDispenserColors();
              if (assigned === 0) throw new Error("Every pump already has a colour");
              setDispensers(await fetchDispensers());
            })
          }
        >
          Assign colours
        </Button>
        <Button
          variant="ghost"
          onClick={() =>
            handleAction("Lights set", async () => {
              const { lit } = await relightDispensers();
              if (lit === 0) throw new Error("No pump has a colour set");
            })
          }
        >
          Set lights
        </Button>
      </div>

      <div className="space-y-3">
        {dispensers.map((d) => (
          <Card key={d.id} className={d.connected === false ? "border-destructive/50" : undefined}>
            <CardHeader className="pb-2">
              <CardTitle className="text-base flex items-center justify-between">
                <span>Dispenser {d.id}</span>
                <span className="text-sm text-muted-foreground">
                  {d.connected === false ? "No pump" : (STATUS_LABELS[d.level_state] ?? "Unknown")}
                </span>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {/* A position with no pump behind it pours nothing, whatever is
                  assigned to it. Said here rather than left to be discovered
                  when a drink quietly stops being on the menu. */}
              {d.connected === false && (
                <p className="bg-card rounded-md border border-dashed border-destructive/50 px-3 py-2 text-xs text-muted-foreground">
                  Nothing answers at this position, so anything assigned here cannot be poured.
                  Check the pump's cable, then restart the machine from Settings.
                </p>
              )}
              {/* Shows what is actually loaded at a glance, which is the whole
                  question this page answers when you are stocking the machine. */}
              <div className="flex items-center gap-3">
                <Thumb
                  item={
                    ingredientList.find((b) => b.id === d.ingredient_id) ?? {
                      name: d.ingredient_name || "?",
                      image_light: "",
                      image_dark: "",
                    }
                  }
                  size={48}
                />
                <div className="min-w-0 flex-1 space-y-1">
                  <IngredientSelect
                    list={ingredientList}
                    value={d.ingredient_id}
                    onChange={(id) => assign(d.id, id)}
                    aria-label={`Ingredient in dispenser ${d.id}`}
                  />
                  {/* Not a fault, but worth saying: a drink pours the amount it
                      asked for from one of them, not that amount from each. */}
                  {duplicates.has(d.ingredient_id) && (
                    <p className="text-xs text-muted-foreground">
                      Also in dispenser {duplicates.get(d.ingredient_id)!.join(" and ")}. Drinks
                      pour from whichever is emptier, so one runs dry and can be swapped while the
                      other keeps going.
                    </p>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-2">
                {/* The pump's own light, so a badge on the menu and a glow at
                    the back of the machine are the same colour. */}
                <label className="flex items-center gap-2 text-sm text-muted-foreground">
                  <input
                    type="color"
                    value={d.led_color || "#000000"}
                    aria-label={`Light colour for dispenser ${d.id}`}
                    onChange={(e) => recolour(d.id, e.target.value)}
                    className="h-8 w-10 cursor-pointer rounded border border-input bg-transparent"
                  />
                  Light
                </label>
                {d.led_color && (
                  <Button variant="ghost" size="sm" onClick={() => recolour(d.id, "")}>
                    Clear
                  </Button>
                )}
              </div>

              <div className="flex gap-2 flex-wrap">
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => handleAction("Test done", () => dispenserTest(d.id))}
                >
                  Test
                </Button>
                {/* Loading a bottle is a thing that happens at this machine,
                    with this page open, so the price goes in here rather than
                    only in the catalogue editor two pages away. */}
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={!d.ingredient_id}
                  title={
                    d.ingredient_id
                      ? "Record what this bottle cost, for drinks poured from here on"
                      : "Nothing loaded in this dispenser"
                  }
                  onClick={() => setPricing(d.ingredient_id)}
                >
                  New bottle
                </Button>
                {/* Pours one standard measure of whatever is loaded here. The
                    amount is the Standard pour setting on the Menu page. */}
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={!d.ingredient_id}
                  title={
                    d.ingredient_id
                      ? `Pour ${units.volume(display.shot_size)} of ${d.ingredient_name}`
                      : "Nothing loaded in this dispenser"
                  }
                  onClick={() =>
                    handleAction(`Poured ${units.volume(display.shot_size)}`, () =>
                      pourShot(d.ingredient_id)
                    )
                  }
                >
                  Shot
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => handleAction("Running forward", () => dispenserOn(d.id))}
                >
                  Forward
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => handleAction("Running reverse", () => dispenserReverse(d.id))}
                >
                  Reverse
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => handleAction("Stopped", () => dispenserOff(d.id))}
                >
                  Stop
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {dispensers.length > 0 && <SaveStatus saving={inFlight > 0} savedAt={savedAt} />}

      {dispensers.length === 0 && (
        <p className="text-center text-muted-foreground pt-4">
          No dispensers found. Make sure the backend is running.
        </p>
      )}

      {pricing !== null &&
        (() => {
          const ingredient = ingredientList.find((b) => b.id === pricing);
          return ingredient ? (
            <BottleDialog ingredient={ingredient} onClose={() => setPricing(null)} onSaved={load} />
          ) : null;
        })()}
    </div>
  );
}
