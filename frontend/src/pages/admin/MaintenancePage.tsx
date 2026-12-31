import { useState, useEffect } from "react";
import type { DispenserInfo } from "@/types";
import { toast } from "sonner";
import {
  cleanAll,
  cleanLeft,
  cleanRight,
  checkLevels,
  resetSystem,
  recoverPump,
  fetchDispensers,
  relightDispensers,
} from "@/api";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { SwitchRow, VolumeRow, SaveStatus } from "@/components/OptionRows";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import PageShell from "@/components/PageShell";

/**
 * Running the pumps by hand, away from the page somebody stocks the bar from.
 *
 * These were a row of buttons across the top of the Dispensers page: Clean
 * All, Clean Left, Clean Right, Reset, Check Levels, Refresh Lights. That page
 * is worked during a party -- a bottle runs out, somebody swaps it, taps it in
 * and carries on -- and the first button on it started every pump in the
 * machine emptying itself into whatever was underneath. Nothing here belongs
 * in the middle of a service.
 *
 * Grouped by what they do to the machine rather than by which endpoint they
 * hit, and each says what actually happens. "Clean Left" told nobody that the
 * pumps run until they are stopped, or that something has to be under them.
 *
 * TODO: a cleaning cycle, run step by step.
 *
 *   What is here is the machinery and not the procedure. These buttons run
 *   every pump forward for ten seconds -- see CLEAN_DURATION in clean.py --
 *   and that is one move out of a job that is several: the tubes have to be
 *   moved from the bottles into something, the something has to be changed
 *   between runs, and the lines have to end up dry rather than full of
 *   whatever they were last flushed with. Staff pressing a button that says
 *   "All pumps" are told none of that, so they have to know the order and
 *   remember where they are in it -- which is how a machine gets put back
 *   together with cleaning water still in the lines.
 *
 *   It wants a screen that walks through it: one instruction at a time, a
 *   button that does that step and only that step, and a way back in if
 *   somebody is interrupted half way. Worth recording when a machine was last
 *   taken through it, so "has anybody cleaned this" stops being a question.
 *
 *   Deliberately not invented here. The steps are a property of the hardware
 *   and whatever the bar flushes with, and a confidently worded procedure that
 *   nobody checked is worse than no procedure at all.
 *
 *   Two more moves belong in it, and in the unload on the Dispensers page:
 *
 *   - Priming. How much liquid it takes to fill a line from the bottle to
 *     the nozzle is a property of each pump's tubing, and nothing records it.
 *     Measured once per pump, it is how far to run forward after loading and
 *     how far to run back before unloading -- and until then a first pour
 *     after a swap comes out short by exactly that much.
 *   - Reversing out on unload. Taking a bottle off a pump leaves the line
 *     full of it, so the next bottle's first pour is the last one's dregs.
 *     Unloading should run the line back into the bottle it came from before
 *     the bottle is lifted away, which wants the priming figure above.
 *
 *   And the end of the night as a routine rather than a memory: every line
 *   reversed out, flushed, and left dry, with the machine saying which step
 *   it is on.
 *
 *   The same goes for what Clean Left and Clean Right actually select. The
 *   code says two fixed sets of dispenser indices, both run forward; the
 *   machine's naming is said to mean motor direction. Whichever it is, the
 *   buttons should say it, and until somebody confirms it against the hardware
 *   they keep the names they have always had.
 */
function PumpRecovery() {
  const [pumps, setPumps] = useState<DispenserInfo[]>([]);
  const [checking, setChecking] = useState<number>();
  const [result, setResult] = useState("");
  useEffect(() => {
    fetchDispensers()
      .then(setPumps)
      .catch(() => setResult("Unable to read pump assignments."));
  }, []);
  async function retry(id: number) {
    setChecking(id);
    setResult("");
    try {
      const response = await recoverPump(id);
      setResult(response.message ?? "");
      setPumps(await fetchDispensers());
    } catch (e) {
      setResult((e as Error).message);
    } finally {
      setChecking(undefined);
    }
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg">Recover a pump</CardTitle>
        <p className="text-sm text-muted-foreground">
          Stop manual runs and cleaning first. Retry checks the selected controller without starting
          its motor or resetting the other pumps. An interrupted drink is never resumed.
        </p>
      </CardHeader>
      <CardContent className="space-y-3">
        <p role="status" className="text-sm font-medium">
          {checking ? "Checking pump " + checking + "…" : result}
        </p>
        <div className="grid gap-2 md:grid-cols-2">
          {[...pumps]
            .sort((a, b) => Number(a.connected) - Number(b.connected) || a.id - b.id)
            .map((p) => (
              <div
                key={p.id}
                className="flex items-center justify-between gap-2 rounded-md border p-2"
              >
                <div className="text-sm">
                  <strong>
                    #{p.id} · {p.ingredient_name || "Unassigned"}
                  </strong>
                  <p className={p.connected ? "text-muted-foreground" : "text-amber-600"}>
                    {p.connected ? "Connected" : "Offline"}
                  </p>
                </div>
                <Button
                  variant="outline"
                  aria-label={"Retry pump " + p.id}
                  disabled={checking !== undefined}
                  onClick={() => retry(p.id)}
                >
                  Retry
                </Button>
              </div>
            ))}
        </div>
      </CardContent>
    </Card>
  );
}

export default function MaintenancePage() {
  const { options, saving, savedAt, commit } = useLiveOptions();

  const run = async (label: string, action: () => Promise<unknown>) => {
    try {
      await action();
      toast.success(label);
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  return (
    <PageShell title="Cleaning & Maintenance">
      <PumpRecovery />
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-lg">Flush the lines</CardTitle>
          <p className="text-muted-foreground text-xs">
            Runs the pumps for ten seconds. Put something under them first — whatever is in the
            tubes comes out, and so does whatever the tubes are standing in. This is one move and
            not a cleaning routine: moving the tubes, changing the water and drying the lines are
            still yours.
          </p>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => run("Cleaning all pumps", cleanAll)}>
            Clean All
          </Button>
          {/* Called what they have always been called, on purpose. What "left"
              and "right" pick out is not settled: clean.py splits the fifteen
              pumps into two fixed sets by index and runs both the same way, so
              the code reads as two groups of pumps -- but the machine's own
              naming is said to be about which way the motors turn, and the
              index sets ({4..10} and {0..3, 11..14}) are not the halves a row
              of pumps would split into either. Renaming them to whichever
              guess is wrong would be worse than leaving the names staff
              already know. See the TODO above. */}
          <Button variant="outline" onClick={() => run("Cleaning left", cleanLeft)}>
            Clean Left
          </Button>
          <Button variant="outline" onClick={() => run("Cleaning right", cleanRight)}>
            Clean Right
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-lg">Ask the machine again</CardTitle>
          <p className="text-muted-foreground text-xs">
            Neither pours anything. Both are for when the screen and the hardware have stopped
            agreeing.
          </p>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => run("Levels re-read", checkLevels)}>
            Re-read the levels
          </Button>
          {/* The patterns live in the pumps' own memory, so a power cycle
              forgets them and a swapped board comes back showing whatever that
              one was told last. Mostly this matters for the alarm flash on an
              empty pump, which is the only thing the lights say on their own. */}
          <Button
            variant="outline"
            onClick={() =>
              run("Lights refreshed", async () => {
                await relightDispensers();
              })
            }
          >
            Refresh the lights
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-lg">Running a pump by hand</CardTitle>
          <p className="text-muted-foreground text-xs">
            Forward, Reverse and Stop on each pump of the Dispensers page: the motor runs for as
            long as somebody holds the button.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Manual pump controls"
            hint="The one pour the machine cannot count, so it leaves the levels wrong."
            checked={Boolean(options?.manual_pump_control)}
            onChange={(v) => commit("manual_pump_control", v)}
          />
          {/* Here rather than with the pouring settings: it sizes a button
              somebody presses while priming a line or checking a pump, which
              is this page's work. */}
          {options && (
            <VolumeRow
              label="Test dispense"
              hint="How much the Test button on the Dispensers page pours."
              value={options.test_dispense_ml}
              onCommit={(v) => commit("test_dispense_ml", v)}
            />
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-lg">Start the pumps over</CardTitle>
          <p className="text-muted-foreground text-xs">
            Reconnects the entire chain. Wait for all pumps to stop first. Older boards may still
            need power removed if they report an unfinished pour.
          </p>
        </CardHeader>
        <CardContent>
          <Button variant="secondary" onClick={() => run("Pumps reset", resetSystem)}>
            Reset the pumps
          </Button>
        </CardContent>
      </Card>

      <SaveStatus saving={saving} savedAt={savedAt} />
    </PageShell>
  );
}
