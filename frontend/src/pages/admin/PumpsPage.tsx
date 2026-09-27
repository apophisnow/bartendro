import { useState } from "react";
import { toast } from "sonner";
import { restartServer } from "@/api";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import { useStatus } from "@/context/StatusContext";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { SwitchRow, VolumeRow, SaveStatus } from "@/components/OptionRows";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";

/**
 * The pumps, and what the machine does when it pours.
 *
 * These were the Machine card at the foot of the Settings hub, under a dozen
 * links, which made the hub half a menu and half a settings page. The level
 * sensors went to their own page, beside the calibration they depend on, and
 * the test dispense to Cleaning & Maintenance, beside the button it sizes.
 */
export default function PumpsPage() {
  const { options, loading, saving, savedAt, commit } = useLiveOptions();
  const { status } = useStatus();
  const [restarting, setRestarting] = useState(false);

  if (loading) {
    return <Waiting />;
  }
  if (!options) return null;

  return (
    <PageShell title="Pumps & pouring">
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">The pumps</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* What it found, above the switch that changes what it does with
              it: the answer to "is the hardware there" comes first. */}
          <div className="bg-card space-y-1 rounded-md border border-dashed px-3 py-2 text-sm">
            <div className="flex justify-between gap-4">
              <span className="text-muted-foreground">Dispensers found</span>
              <span className="font-medium">{status?.dispensers ?? "--"}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-muted-foreground">Hardware</span>
              <span className="font-medium">
                {status?.software_only ? "Simulated (no router board)" : "Connected"}
              </span>
            </div>
          </div>
          {/* Settled when the process comes up, so it cannot take effect on
              its own -- the serial port and the dispenser count are read once.
              Saying so, with the way to do it right there, beats a setting
              that appears to do nothing. */}
          <SwitchRow
            label="Simulate the hardware"
            hint="Takes effect when the server restarts."
            checked={options.simulate_hardware}
            onChange={(v) => commit("simulate_hardware", v)}
          />
          {status?.simulate_forced && (
            <p className="bg-card rounded-md border border-dashed px-3 py-2 text-xs text-muted-foreground">
              Simulation is being forced by <code>BARTENDRO_SOFTWARE_ONLY</code> in{" "}
              <code>/etc/default/bartendro</code>, so this setting cannot turn it off until that is
              changed.
            </p>
          )}

          {!status?.simulate_forced &&
            options.simulate_hardware !== (status?.software_only ?? options.simulate_hardware) && (
              <div className="bg-card flex flex-wrap items-center gap-3 rounded-md border border-dashed px-3 py-2 text-sm">
                <span className="min-w-0 flex-1">
                  The machine is still {status?.software_only ? "simulating" : "using the hardware"}
                  . Restart to change that.
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={restarting}
                  onClick={async () => {
                    setRestarting(true);
                    try {
                      await restartServer();
                      toast.success("Restarting -- the screen will come back on its own");
                    } catch (err) {
                      toast.error((err as Error).message);
                      setRestarting(false);
                    }
                  }}
                >
                  {restarting ? "Restarting..." : "Restart now"}
                </Button>
              </div>
            )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Pouring</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Turbo mode"
            hint="Full speed over 20 ml. Faster, a little less exact."
            checked={options.turbo_mode}
            onChange={(v) => commit("turbo_mode", v)}
          />
          <VolumeRow
            label="Max per ingredient in a drink"
            hint="Batch pours ignore it."
            value={options.max_ingredient_ml}
            onCommit={(v) => commit("max_ingredient_ml", v)}
          />
        </CardContent>
      </Card>

      <SaveStatus saving={saving} savedAt={savedAt} />
    </PageShell>
  );
}
