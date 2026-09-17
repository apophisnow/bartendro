import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { restartServer } from "@/api";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import { useStatus } from "@/context/StatusContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { SwitchRow, VolumeRow, SaveStatus } from "@/components/OptionRows";
import { ChevronRight, Users } from "lucide-react";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";
import { SECTIONS, ADVANCED, offered } from "@/lib/adminRoutes";

function SectionLink({
  to,
  icon: Icon,
  title,
  detail,
}: {
  to: string;
  icon: typeof Users;
  title: string;
  detail: string;
}) {
  return (
    <Link
      to={to}
      className="bg-card flex items-center gap-3 rounded-lg border p-3 transition-colors hover:bg-accent"
    >
      <Icon className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-medium">{title}</span>
        <span className="block text-xs text-muted-foreground">{detail}</span>
      </span>
      <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
    </Link>
  );
}

export default function SettingsPage() {
  const { options, loading, saving, savedAt, commit } = useLiveOptions();
  const { status } = useStatus();
  // Which sections are worth offering: a page about reading tags is furniture
  // on a machine that is not reading any.
  const { options: display } = useDisplayOptions();
  const [restarting, setRestarting] = useState(false);

  if (loading) {
    return <Waiting />;
  }
  if (!options) return null;

  return (
    <PageShell title="Settings">
      <div className="space-y-2">
        {offered(SECTIONS, display).map((section) => (
          <SectionLink key={section.to} {...section} />
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Machine</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* What it found, above the switches that change what it does with
              it. This was a card of its own at the bottom of the page, which
              put the answer to "is the hardware there" below three screens of
              settings about the hardware. */}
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
          <SwitchRow
            label="Liquid level sensors"
            hint="Refuse to pour from a bottle the sensors say is empty."
            checked={options.use_liquid_level_sensors}
            onChange={(v) => commit("use_liquid_level_sensors", v)}
          />
          {/* Settled when the process comes up, so it cannot take effect on
              its own -- the serial port and the dispenser count are read once.
              Saying so, with the way to do it right there, beats a setting
              that appears to do nothing. */}
          <SwitchRow
            label="Simulate the hardware"
            hint="Run with no router board attached, pretending every pour worked. Takes effect when the server restarts."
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
          <SwitchRow
            label="Turbo mode"
            hint="Run the pumps at full speed for anything over 20 ml. Faster, and a little less exact. Small amounts stay slow either way."
            checked={options.turbo_mode}
            onChange={(v) => commit("turbo_mode", v)}
          />
          <SwitchRow
            label="Shotbot mode"
            hint="For a single-dispenser machine that pours shots rather than mixed drinks. Forced on when only one dispenser is found."
            checked={options.use_shotbot_ui}
            onChange={(v) => commit("use_shotbot_ui", v)}
          />
          <VolumeRow
            label="Max per ingredient in a drink"
            hint="Sanity check on an ordinary pour, so a mistyped recipe cannot empty a bottle. Batch pours ignore it."
            value={options.max_ingredient_ml}
            onCommit={(v) => commit("max_ingredient_ml", v)}
          />
          <VolumeRow
            label="Test dispense"
            hint="How much the Test button on the Dispensers page pours."
            value={options.test_dispense_ml}
            onCommit={(v) => commit("test_dispense_ml", v)}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Advanced</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Show advanced tools"
            hint="Extra pages for setting a machine up or working out why one is misbehaving. Nothing here is needed to run a bar."
            checked={options.show_advanced_tools}
            onChange={(v) => commit("show_advanced_tools", v)}
          />
          {options.show_advanced_tools &&
            offered(ADVANCED, display).map((section) => (
              <SectionLink key={section.to} {...section} />
            ))}
        </CardContent>
      </Card>

      <SaveStatus saving={saving} savedAt={savedAt} />
    </PageShell>
  );
}
