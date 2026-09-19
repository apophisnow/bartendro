import { useLiveOptions } from "@/hooks/useLiveOptions";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import {
  SwitchRow,
  NumberRow,
  ChoiceRow,
  PresetMlRow,
  VolumeRow,
  SaveStatus,
} from "@/components/OptionRows";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";

/**
 * How drinks are presented to whoever walks up to the machine.
 *
 * Everything here changes the customer-facing screen. Anything about the
 * machine itself -- credentials, network, hardware -- lives under Settings.
 */
export default function MenuPage() {
  const { options, loading, saving, savedAt, commit, update } = useLiveOptions();

  if (loading) {
    return <Waiting />;
  }
  if (!options) return null;

  return (
    <PageShell title="Menu">
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Serving sizes</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <VolumeRow
            label="Default size for parts recipes"
            hint="A recipe written in ml or oz says its own size and ignores this."
            value={options.drink_size}
            onCommit={(v) => commit("drink_size", v)}
          />
          <PresetMlRow
            label="Standard pour"
            hint="The base spirit in a drink, whatever the recipe says. Mixers and equal-parts drinks are untouched."
            value={options.standard_pour_ml}
            presets={options.metric ? [30, 45, 60] : [30, 44, 59]}
            onCommit={(v) => commit("standard_pour_ml", v)}
          />
          <PresetMlRow
            label="Shot"
            hint="Need not match the standard pour."
            value={options.shot_size}
            presets={options.metric ? [30, 45, 60] : [30, 44, 59]}
            onCommit={(v) => commit("shot_size", v)}
          />
          {/* Here rather than under "who may pour", where it was filed as a
              permission. It is a tolerance: the number a shape was entered as
              describes the shape well and any particular glass of it only
              roughly, which is why the default is to keep a little back. */}
          <SwitchRow
            label="Use exact glass sizes"
            hint="Off, a drink is held to a tenth under the glass's stated size. On, the number entered is the number used."
            checked={options.exact_glass_sizes}
            onChange={(v) => commit("exact_glass_sizes", v)}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">What guests can choose</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Size"
            checked={options.show_size}
            onChange={(v) => commit("show_size", v)}
          />
          {/* One answer rather than two switches and a rule about which of
              them wins. The two options behind it are still two booleans --
              the card reads them, and a database that already has both on
              still works -- but there is no longer a way to set that state
              from here, so the rule has nothing left to arbitrate. */}
          <ChoiceRow
            label="Strength"
            hint="Mixers are unchanged either way."
            value={options.show_strength ? "slider" : options.show_double ? "double" : "none"}
            choices={[
              { value: "none", label: "Fixed" },
              { value: "double", label: "Double" },
              { value: "slider", label: "Slider" },
            ]}
            onChange={(v) => {
              commit("show_strength", v === "slider");
              commit("show_double", v === "double");
            }}
          />
          {options.show_strength && (
            <NumberRow
              label="Strength steps"
              hint="Choices either side of normal on that slider. Two gives half, 0.75x, normal, 1.5x, double."
              value={options.strength_steps}
              onChange={(v) => update("strength_steps", v)}
              onCommit={(v) => commit("strength_steps", v)}
            />
          )}
          <SwitchRow
            label="Taster"
            checked={options.show_taster}
            onChange={(v) => commit("show_taster", v)}
          />
          {/* Next to the switch that turns it on rather than up among the
              serving sizes, where it was the same word twice on one page and
              a volume that meant nothing while the switch was off. */}
          {options.show_taster && (
            <VolumeRow
              label="Taster size"
              value={options.taster_size}
              onCommit={(v) => commit("taster_size", v)}
            />
          )}
        </CardContent>
      </Card>

      <SaveStatus saving={saving} savedAt={savedAt} />
    </PageShell>
  );
}
