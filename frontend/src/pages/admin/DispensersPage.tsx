import { useState, useEffect, useCallback, useRef } from "react";
import { toast } from "sonner";
import type { Container, DispenserInfo, Ingredient } from "@/types";
import {
  fetchDispensers,
  fetchIngredients,
  listContainers,
  scanContainer,
  watchScans,
  saveDispensers,
  relightDispensers,
  pointAtDispenser,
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
import { Lightbulb } from "lucide-react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import Thumb from "@/components/Thumb";
import { SaveStatus } from "@/components/OptionRows";
import IngredientSelect from "@/components/IngredientSelect";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useUnits } from "@/hooks/useUnits";
import BottleDialog from "@/components/BottleDialog";
import FillDialog from "@/components/FillDialog";
import VesselShelf from "@/components/VesselShelf";
import { reparentOrphans } from "@/lib/ingredientTree";
import { percentFull } from "@/lib/vessels";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";

const STATUS_LABELS: Record<number, string> = {
  0: "Out",
  1: "OK",
  2: "Low",
};

/**
 * What the next tap is for, when the bar tags its bottles.
 *
 * Stocking the machine is a physical act with both hands full: a fresh jug goes
 * in and the tag on it goes past the reader. Picking the answer once and then
 * tapping is the whole feature, exactly as it is on the glassware page -- the
 * alternative is finding a pump in a list while holding two litres of orange
 * juice.
 *
 * Refill is the everyday one and needs no pump picked, because the same vessel
 * comes back to the same pump all night.
 */
type Mode = null | { kind: "refill" } | { kind: "stand"; dispenserId: number };

/** How long ago, in the roughest terms a bar needs. */
function agesAgo(at: number) {
  if (!at) return "never filled";
  const hours = (Date.now() / 1000 - at) / 3600;
  if (hours < 1) return "filled just now";
  if (hours < 24) return `filled ${Math.round(hours)}h ago`;
  return `filled ${Math.round(hours / 24)}d ago`;
}

export default function DispensersPage() {
  const { options: display } = useDisplayOptions();
  const units = useUnits();
  // Which pump's bottle is being priced, if any. Here rather than on the
  // ingredient editor alone because this is the page somebody is looking at
  // with the empty bottle in their hand.
  //
  // The pump rather than the ingredient, because two pumps can hold the same
  // thing in two vessels bought at two prices -- which is the case the
  // per-vessel price exists for.
  const [pricing, setPricing] = useState<number | null>(null);
  const [dispensers, setDispensers] = useState<DispenserInfo[]>([]);
  //: Every tagged vessel, including any not standing on a pump. Listed below
  //: the pumps rather than on a tab of its own: this is the page somebody is
  //: at with a jug in their hand.
  const [vessels, setVessels] = useState<Container[]>([]);
  const [ingredientList, setIngredientList] = useState<Ingredient[]>([]);
  const [loading, setLoading] = useState(true);
  // Counted, not a flag: two rows changed in quick succession each have a
  // request in flight, and the first to land must not clear the notice.
  const [inFlight, setInFlight] = useState(0);
  const [savedAt, setSavedAt] = useState(0);
  const [mode, setMode] = useState<Mode>(null);
  //: How many bottles this run of tapping has got through, so somebody
  //: restocking can see it is working without reading the list.
  const [tally, setTally] = useState(0);
  // Read inside the scan handler, which is set up once and would otherwise
  // close over whichever mode was showing when the page loaded.
  const running = useRef<Mode>(null);
  const tagsOnBottles = Boolean(display.nfc_containers);

  const load = useCallback(() => {
    Promise.all([fetchDispensers(), fetchIngredients()])
      .then(([d, b]) => {
        setDispensers(d);
        setIngredientList(reparentOrphans(b));
      })
      .catch((err) => toast.error(err.message))
      .finally(() => setLoading(false));
    // Separately, and quietly: a bar that does not tag its bottles has none
    // of these and should not see an error about it.
    listContainers()
      .then(setVessels)
      .catch(() => undefined);
  }, []);

  useEffect(load, [load]);

  /** The one place the mode moves, so the ref and the tally move with it. */
  const pick = (next: Mode) => {
    running.current = next;
    setMode(next);
    setTally(0);
  };

  // A bottle held against the reader, once somebody has said what the tap is
  // for. Nothing picked means nothing happens: this page is open all evening,
  // and a tap nobody asked for should not restock a pump.
  useEffect(() => {
    if (!tagsOnBottles) return;
    return watchScans(async (uid) => {
      const now = running.current;
      if (!now) return;
      try {
        const result = await scanContainer(uid, now.kind === "stand" ? now.dispenserId : 0);
        const vessel = result.container;
        toast.success(
          now.kind === "stand"
            ? `${vessel?.ingredient_name || "That bottle"} is on dispenser ${now.dispenserId}`
            : `${vessel?.ingredient_name || "That bottle"} is full again`
        );
        setTally((n) => n + 1);
        load();
      } catch (err) {
        toast.error((err as Error).message);
      }
    });
  }, [load, tagsOnBottles]);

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
    return <Waiting />;
  }

  return (
    <PageShell title="Dispensers" wide>
      {/* Pick the answer once, then tap. Restocking is done with both hands
          full, and the alternative is finding a pump in a list while holding
          a two-litre jug. */}
      {tagsOnBottles && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-lg">What is the next tap for?</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant={mode === null ? "default" : "secondary"}
                onClick={() => pick(null)}
              >
                Nothing
              </Button>
              <Button
                size="sm"
                variant={mode?.kind === "refill" ? "default" : "secondary"}
                onClick={() => pick({ kind: "refill" })}
              >
                Filled up
              </Button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-muted-foreground">Put on</span>
              {dispensers.map((d) => (
                <Button
                  key={d.id}
                  size="sm"
                  variant={
                    mode?.kind === "stand" && mode.dispenserId === d.id ? "default" : "secondary"
                  }
                  onClick={() => pick({ kind: "stand", dispenserId: d.id })}
                >
                  {d.id}
                </Button>
              ))}
            </div>

            <p className="text-sm">
              {mode ? (
                <>
                  <span className="font-medium">{tally}</span> tapped. Keep going, or pick something
                  else above.
                </>
              ) : (
                <span className="text-muted-foreground">
                  A bottle tapped onto a pump takes over that pump and counts as full. One the
                  machine has not seen becomes a bottle as it goes.
                </span>
              )}
            </p>
          </CardContent>
        </Card>
      )}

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
        {/* The patterns live in the pumps' own memory, so a power cycle
            forgets them and a swapped board comes back showing whatever that
            one was told last. Mostly this matters for the alarm flash on an
            empty pump, which is the only thing the lights say on their own. */}
        <Button
          variant="ghost"
          onClick={() =>
            handleAction("Lights refreshed", async () => {
              await relightDispensers();
            })
          }
        >
          Refresh lights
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
                  {/* Which vessel is standing here, and when it was last
                      filled. The pump's own reading says whether there is
                      liquid in it; this says which bottle that is. */}
                  {d.container && (
                    <p className="text-xs text-muted-foreground">
                      {d.container.label || d.container.nfc_uid}
                      {d.container.capacity_ml > 0 && (
                        <>
                          {" — "}
                          {units.volume(d.container.remaining_ml)} of{" "}
                          {units.volume(d.container.capacity_ml)}
                          {percentFull(d.container) !== null && ` (${percentFull(d.container)}%)`}
                        </>
                      )}
                      {" · "}
                      {agesAgo(d.container.filled_at)}
                      {/* What a pour out of this one costs, which is the whole
                          point of saying what went into it. Against what went
                          in rather than against what the jug holds. */}
                      {d.container.filled_ml > 0 && d.container.cost > 0 && (
                        <>
                          {" · "}
                          {units.money((d.container.cost / d.container.filled_ml) * 44)} a pour
                        </>
                      )}
                    </p>
                  )}
                  {duplicates.has(d.ingredient_id) && (
                    <p className="text-xs text-muted-foreground">
                      Also in dispenser {duplicates.get(d.ingredient_id)!.join(" and ")}. Drinks
                      pour from whichever is emptier, so one runs dry and can be swapped while the
                      other keeps going.
                    </p>
                  )}
                </div>
              </div>
              <div className="flex gap-2 flex-wrap">
                {/* Which of fifteen identical pumps is this one. Asked and
                    answered in the same moment, which is why it replaced the
                    colours: nothing to remember, and nothing to go stale when
                    a bottle moves to another pump. */}
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={async () => {
                    // Not handleAction: the answer carries how long the rest
                    // stay dark, and a screen that does not say so leaves
                    // somebody wondering whether they have broken the bar.
                    try {
                      const { seconds } = await pointAtDispenser(d.id);
                      toast.success(
                        `Dispenser ${d.id} is lit — the rest go dark for ${seconds} seconds`
                      );
                    } catch (err) {
                      toast.error((err as Error).message);
                    }
                  }}
                >
                  <Lightbulb className="mr-1.5 h-3.5 w-3.5" />
                  Show me this one
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => handleAction("Test done", () => dispenserTest(d.id))}
                >
                  Test
                </Button>
                {/* Loading a bottle is a thing that happens at this machine,
                    with this page open, so the price goes in here rather than
                    only in the catalogue editor two pages away.
                    
                    Two dialogs behind one button. A pump carrying a tagged
                    vessel is asked what went into it, which is the only thing
                    the machine cannot work out; one without is asked what a
                    bottle of this costs, which is the catalogue. */}
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={!d.ingredient_id}
                  title={
                    d.ingredient_id
                      ? d.container
                        ? "Say what has gone into the vessel on this pump"
                        : "Record what this bottle cost, for drinks poured from here on"
                      : "Nothing loaded in this dispenser"
                  }
                  onClick={() => setPricing(d.id)}
                >
                  {d.container ? "Filled it" : "New bottle"}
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

      {/* Only for a bar that tags them. Without the setting there is nothing
          in the list and no way to put anything in it. */}
      {tagsOnBottles && <VesselShelf vessels={vessels} onChanged={load} />}

      {dispensers.length > 0 && <SaveStatus saving={inFlight > 0} savedAt={savedAt} />}

      {dispensers.length === 0 && (
        <p className="text-center text-muted-foreground pt-4">
          No dispensers found. Make sure the backend is running.
        </p>
      )}

      {pricing !== null &&
        (() => {
          const pump = dispensers.find((d) => d.id === pricing);
          const ingredient = ingredientList.find((b) => b.id === pump?.ingredient_id);
          if (pump?.container) {
            return (
              <FillDialog
                vessel={pump.container}
                ingredient={ingredient}
                onClose={() => setPricing(null)}
                onFilled={load}
              />
            );
          }
          return ingredient ? (
            <BottleDialog
              ingredient={ingredient}
              container={pump?.container}
              onClose={() => setPricing(null)}
              onSaved={load}
            />
          ) : null;
        })()}
    </PageShell>
  );
}
