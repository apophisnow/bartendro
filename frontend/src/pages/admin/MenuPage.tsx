import { useLiveOptions } from "@/hooks/useLiveOptions";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { SwitchRow, NumberRow, PresetMlRow, SaveStatus } from "@/components/OptionRows";
import { mlToOz } from "@/formula";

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

  /**
   * Sizes are stored in millilitres whatever the guest screen shows, so the
   * field stays in ml and the other unit is offered alongside. Editing in the
   * display unit would round-trip through a conversion on every save and walk
   * the stored value away from what was typed.
   */
  const alsoIn = (ml: number) =>
    options.metric ? undefined : `${Math.round(ml)} ml is ${mlToOz(ml).toFixed(1)} oz`;

  return (
    <div className="max-w-lg mx-auto px-4 py-6 space-y-6">
      <h2 className="text-2xl font-bold text-center">Menu</h2>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Serving sizes (ml)</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <NumberRow
            label="Default size for parts recipes"
            hint={
              "Used by recipes written in parts, which are a ratio and have no " +
              "size of their own. A recipe written in ml or oz already says how " +
              "big it is and ignores this." +
              (options.metric ? "" : ` ${alsoIn(options.drink_size)}.`)
            }
            value={options.drink_size}
            onChange={(v) => update("drink_size", v)}
            onCommit={(v) => commit("drink_size", v)}
          />
          <PresetMlRow
            label="Standard pour"
            hint="How much of a drink's base spirit goes in, whatever the recipe says. Mixers are untouched, so raising this makes drinks stronger and lowering it makes them longer. Applies to drinks built on a single spirit; equal-parts drinks like a Negroni keep the balance their recipe sets. A guest's Double applies on top."
            value={options.standard_pour_ml}
            metric={options.metric}
            presets={
              options.metric
                ? [
                    { ml: 30, label: "30 ml" },
                    { ml: 45, label: "45 ml" },
                    { ml: 60, label: "60 ml" },
                  ]
                : [
                    { ml: 30, label: "1 oz" },
                    { ml: 44, label: "1\u00bd oz" },
                    { ml: 59, label: "2 oz" },
                  ]
            }
            onCommit={(v) => commit("standard_pour_ml", v)}
          />
          <PresetMlRow
            label="Shot"
            hint="A spirit poured on its own, which need not match the standard pour. This is what the Shot button on the Dispensers page delivers."
            value={options.shot_size}
            metric={options.metric}
            presets={
              options.metric
                ? [
                    { ml: 30, label: "30 ml" },
                    { ml: 45, label: "45 ml" },
                    { ml: 60, label: "60 ml" },
                  ]
                : [
                    { ml: 30, label: "1 oz" },
                    { ml: 44, label: "1\u00bd oz" },
                    { ml: 59, label: "2 oz" },
                  ]
            }
            onCommit={(v) => commit("shot_size", v)}
          />
          <NumberRow
            label="Taster"
            hint={alsoIn(options.taster_size)}
            value={options.taster_size}
            onChange={(v) => update("taster_size", v)}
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
          <SwitchRow
            label="I'm feeling lucky"
            hint="Not built yet in this interface -- the switch has no effect."
            checked={options.show_feeling_lucky}
            onChange={(v) => commit("show_feeling_lucky", v)}
          />
          <Separator />
          <SwitchRow
            label="Metric units"
            hint="Millilitres rather than ounces."
            checked={options.metric}
            onChange={(v) => commit("metric", v)}
          />
        </CardContent>
      </Card>

      <SaveStatus saving={saving} savedAt={savedAt} />
    </div>
  );
}
