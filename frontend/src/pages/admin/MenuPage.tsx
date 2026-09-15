import { useLiveOptions } from "@/hooks/useLiveOptions";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { SwitchRow, NumberRow, PresetMlRow, VolumeRow, SaveStatus } from "@/components/OptionRows";

/**
 * How drinks are presented to whoever walks up to the machine.
 *
 * Everything here changes the customer-facing screen. Anything about the
 * machine itself -- credentials, network, hardware -- lives under Settings.
 */
export default function MenuPage() {
  const { options, loading, saving, savedAt, commit, update } = useLiveOptions();

  if (loading) {
    return (
      <div className="flex justify-center pt-12">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }
  if (!options) return null;

  return (
    <div className="max-w-lg mx-auto px-4 py-6 space-y-6">
      <h2 className="text-2xl font-bold text-center">Menu</h2>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Serving sizes</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <VolumeRow
            label="Default size for parts recipes"
            hint={
              "Used by recipes written in parts, which are a ratio and have no " +
              "size of their own. A recipe written in ml or oz already says how " +
              "big it is and ignores this."
            }
            value={options.drink_size}
            onCommit={(v) => commit("drink_size", v)}
          />
          <PresetMlRow
            label="Standard pour"
            hint="How much of a drink's base spirit goes in, whatever the recipe says. Mixers are untouched, so raising this makes drinks stronger and lowering it makes them longer. Applies to drinks built on a single spirit; equal-parts drinks like a Negroni keep the balance their recipe sets. A guest's Double applies on top."
            value={options.standard_pour_ml}
            presets={options.metric ? [30, 45, 60] : [30, 44, 59]}
            onCommit={(v) => commit("standard_pour_ml", v)}
          />
          <PresetMlRow
            label="Shot"
            hint="A spirit poured on its own, which need not match the standard pour. This is what the Shot button on the Dispensers page delivers."
            value={options.shot_size}
            presets={options.metric ? [30, 45, 60] : [30, 44, 59]}
            onCommit={(v) => commit("shot_size", v)}
          />
          <VolumeRow
            label="Taster"
            hint="A quarter-size pour, when the size choices offer one."
            value={options.taster_size}
            onCommit={(v) => commit("taster_size", v)}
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
            hint="Lets people pick a smaller or larger pour."
            checked={options.show_size}
            onChange={(v) => commit("show_size", v)}
          />
          <SwitchRow
            label="Double"
            hint="A single switch offering twice the standard pour of the drink's base spirit. Mixers are unchanged."
            checked={options.show_double}
            onChange={(v) => commit("show_double", v)}
          />
          <SwitchRow
            label="Strength choices"
            hint="A slider from half strength up to a double, instead of the plain Double switch. Takes precedence when both are on."
            checked={options.show_strength}
            onChange={(v) => commit("show_strength", v)}
          />
          <NumberRow
            label="Strength steps"
            hint="Choices either side of normal on that slider. Two gives half, 0.75x, normal, 1.5x, double."
            value={options.strength_steps}
            onChange={(v) => update("strength_steps", v)}
            onCommit={(v) => commit("strength_steps", v)}
          />
          <SwitchRow
            label="Taster"
            hint="Adds a quarter-size pour to the size choices."
            checked={options.show_taster}
            onChange={(v) => commit("show_taster", v)}
          />
        </CardContent>
      </Card>

      <SaveStatus saving={saving} savedAt={savedAt} />
    </div>
  );
}
