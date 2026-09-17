import { toast } from "sonner";
import {
  cleanAll,
  cleanLeft,
  cleanRight,
  checkLevels,
  resetSystem,
  relightDispensers,
} from "@/api";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { SwitchRow, SaveStatus } from "@/components/OptionRows";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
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
 *   The same goes for what Clean Left and Clean Right actually select. The
 *   code says two fixed sets of dispenser indices, both run forward; the
 *   machine's naming is said to mean motor direction. Whichever it is, the
 *   buttons should say it, and until somebody confirms it against the hardware
 *   they keep the names they have always had.
 */
export default function MaintenancePage() {
  const { options, saving, savedAt, commit } = useLiveOptions();
  // The dispensers page reads this through the display options, which are
  // fetched once. Without reloading them it goes on offering -- or not
  // offering -- the buttons until somebody reloads the page.
  const { reload: reloadDisplay } = useDisplayOptions();

  const run = async (label: string, action: () => Promise<unknown>) => {
    try {
      await action();
      toast.success(label);
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  return (
    <PageShell title="Maintenance">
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
        <CardContent>
          <SwitchRow
            label="Offer Forward, Reverse and Stop"
            hint="Off by default, because it is the one pour the machine does not count — it cannot know how long the button was held, so a bottle emptied this way leaves a count saying it is full and a bar that finds out mid-drink. Everything needed during service is measured instead: a shot, a test dispense, a fill. Worth having where the bar is one person and a machine they built."
            checked={Boolean(options?.manual_pump_control)}
            onChange={async (v) => {
              await commit("manual_pump_control", v);
              await reloadDisplay();
            }}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-lg">Start the pumps over</CardTitle>
          <p className="text-muted-foreground text-xs">
            Re-runs the machine's handshake with every pump board. Nothing is lost — no drink, no
            recipe, no setting — but anything pouring stops where it is.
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
