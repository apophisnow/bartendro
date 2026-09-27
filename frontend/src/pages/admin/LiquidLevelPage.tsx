import { useState, useEffect, useCallback } from "react";
import { toast } from "sonner";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import type { LiquidLevelState } from "@/types";
import {
  fetchLiquidLevels,
  setLiquidLevel,
  testLiquidLevel,
  checkLevels,
  fetchDispensers,
} from "@/api";
import type { DispenserInfo } from "@/types";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { RefreshCw, FlaskConical } from "lucide-react";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";
import { SwitchRow, SaveStatus } from "@/components/OptionRows";
import { useLiveOptions } from "@/hooks/useLiveOptions";

export default function LiquidLevelPage() {
  const [state, setState] = useState<LiquidLevelState | null>(null);
  const [dispensers, setDispensers] = useState<DispenserInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const { options, saving, savedAt, commit } = useLiveOptions();

  const apply = useCallback(([levels, disp]: [LiquidLevelState, DispenserInfo[]]) => {
    setState(levels);
    setDispensers(disp);
  }, []);

  const read = useCallback(
    () =>
      Promise.all([
        fetchLiquidLevels(),
        fetchDispensers().catch(() => [] as DispenserInfo[]),
      ]) as Promise<[LiquidLevelState, DispenserInfo[]]>,
    []
  );

  const refresh = useCallback(() => read().then(apply), [read, apply]);

  useEffect(() => {
    read()
      .then(apply)
      .catch((err) => toast.error((err as Error).message))
      .finally(() => setLoading(false));
  }, [read, apply]);

  // Quietly, unlike the first read above: a table already on screen is better
  // than a toast about a refresh nobody asked for.
  useLiveRefresh(
    () =>
      void read()
        .then(apply)
        .catch(() => undefined)
  );

  /** Every calibration action ends by re-reading, so the table never lies. */
  const run = async (key: string, message: string, fn: () => Promise<unknown>) => {
    setBusy(key);
    try {
      await fn();
      await refresh();
      toast.success(message);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(null);
    }
  };

  if (loading) {
    return <Waiting />;
  }

  if (!state) return null;

  const nameFor = (id: number) =>
    dispensers.find((d) => d.id === id)?.ingredient_name || `Dispenser ${id}`;

  return (
    <PageShell title="Liquid levels" width="wide">
      {/* The switch was on the Settings hub, and this page carried a warning
          sending people back there to find it. It belongs beside the
          calibration it depends on. */}
      {options && (
        <Card>
          <CardContent className="space-y-4">
            <SwitchRow
              label="Liquid level sensors"
              hint="Refuse to pour from a bottle the sensors say is empty. Calibrating works either way."
              checked={options.use_liquid_level_sensors}
              onChange={(v) =>
                void commit("use_liquid_level_sensors", v)
                  .then(refresh)
                  .catch(() => undefined)
              }
            />
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">How this works</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm text-muted-foreground">
          <ol className="list-decimal space-y-1 pl-5">
            <li>Put the sensor tube into a bottle or glass of water.</li>
            <li>
              Raise the tube to the height you want to count as{" "}
              <strong className="text-foreground">Low</strong>, then press Set Low.
            </li>
            <li>
              Move it to the <strong className="text-foreground">Out</strong> height and press Set
              Out.
            </li>
          </ol>
          <p>
            The machine records whatever the sensor reads at the moment you press the button, so the
            tube has to be where you want the mark, in liquid, right then. Low is the warning; Out
            is where it refuses to pour.
          </p>
          <p>
            <strong className="text-foreground">The reading goes up with more liquid</strong>, so
            Low sits above Out. It is a raw sensor value, not a percentage &mdash; the dispenser
            firmware ships with Low at 140 and Out at 90. A reading down near Out means the tube is
            barely in liquid, or out of it.
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Set every dispenser at once</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            disabled={busy !== null}
            onClick={() =>
              run("all-low", "Low mark set from the current levels", () =>
                setLiquidLevel("low", "all")
              )
            }
          >
            Mark all as Low
          </Button>
          <Button
            variant="secondary"
            disabled={busy !== null}
            onClick={() =>
              run("all-out", "Out mark set from the current levels", () =>
                setLiquidLevel("out", "all")
              )
            }
          >
            Mark all as Out
          </Button>
          <Button
            variant="ghost"
            disabled={busy !== null}
            onClick={() => run("check", "Levels re-checked", checkLevels)}
          >
            <RefreshCw className={busy === "check" ? "h-4 w-4 animate-spin" : "h-4 w-4"} />
            Re-check now
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Per dispenser</CardTitle>
        </CardHeader>
        <CardContent className="space-y-1">
          <div className="grid grid-cols-[1fr_auto_auto_auto] gap-x-3 pb-2 text-xs text-muted-foreground">
            <span>Dispenser</span>
            <span className="text-right">Now</span>
            <span className="text-right">Low</span>
            <span className="text-right">Out</span>
          </div>
          <Separator />
          {state.dispensers.map((d) => {
            // The backend sends null for a sensor that would not answer.
            const unreadable = d.current === null;
            // More liquid reads higher, so it is a LOW number that means the
            // tube is barely wet -- calibrating against that gives thresholds
            // the machine can never satisfy. The old page put it the other way
            // round ("greater than 80"), meaning the reading should be above
            // roughly the out threshold to confirm the tube is submerged.
            const probablyDry = d.current !== null && d.current < 90;
            return (
              <div key={d.id} className="py-2 space-y-2">
                <div className="grid grid-cols-[1fr_auto_auto_auto] items-center gap-x-3 text-sm">
                  <span className="truncate">
                    <span className="text-muted-foreground mr-2">{d.id}</span>
                    {nameFor(d.id)}
                  </span>
                  <span className="text-right tabular-nums font-medium">
                    {unreadable ? (
                      <Badge variant="outline">no reply</Badge>
                    ) : probablyDry ? (
                      <span
                        className="text-destructive"
                        title="Near the out threshold -- the tube may not be in liquid"
                      >
                        {d.current}
                      </span>
                    ) : (
                      d.current
                    )}
                  </span>
                  <span className="text-right tabular-nums text-muted-foreground">
                    {d.low ?? "--"}
                  </span>
                  <span className="text-right tabular-nums text-muted-foreground">
                    {d.out ?? "--"}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy !== null || unreadable}
                    onClick={() =>
                      run(`low-${d.id}`, `Low mark set for ${nameFor(d.id)}`, () =>
                        // The web service numbers dispensers from zero.
                        setLiquidLevel("low", d.id - 1)
                      )
                    }
                  >
                    Set Low
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy !== null || unreadable}
                    onClick={() =>
                      run(`out-${d.id}`, `Out mark set for ${nameFor(d.id)}`, () =>
                        setLiquidLevel("out", d.id - 1)
                      )
                    }
                  >
                    Set Out
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={busy !== null || unreadable}
                    onClick={() =>
                      run(`test-${d.id}`, `Tested ${nameFor(d.id)}`, () =>
                        testLiquidLevel(d.id - 1)
                      )
                    }
                  >
                    <FlaskConical className="h-3 w-3" />
                    Test
                  </Button>
                </div>
              </div>
            );
          })}
        </CardContent>
      </Card>
      <SaveStatus saving={saving} savedAt={savedAt} />
    </PageShell>
  );
}
