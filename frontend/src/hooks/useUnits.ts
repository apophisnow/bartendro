import { useMemo } from "react";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import {
  alsoIn,
  formatLargeVolume,
  formatMoney,
  formatVolume,
  formatWeight,
  fromDisplayWeight,
  toDisplayWeight,
  volumeUnit,
  weightUnit,
} from "@/lib/units";

/**
 * The bar's units, bound to the bar's settings.
 *
 * One hook rather than reading `options.metric` at every call site, because
 * that is how the setting came to be honoured on four screens and ignored on
 * the other nine: each place that showed a volume had to remember to ask, and
 * most of them did not. Asking for a formatter instead makes forgetting take
 * effort.
 *
 * Reads the display options, which every screen has -- including the drinks
 * menu, which is not logged in and so cannot see the settings table.
 */
export function useUnits() {
  const { options } = useDisplayOptions();
  const metric = Boolean(options.metric);
  const currency = options.currency_symbol || "$";

  return useMemo(
    () => ({
      metric,
      currency,
      /** A pour, a recipe line, a glass. */
      volume: (ml: number) => formatVolume(ml, metric),
      /** A night's worth: litres rather than millilitres once it is one.
       *  `places` is for ounces, which otherwise round to whole ones. */
      largeVolume: (ml: number, places?: number) => formatLargeVolume(ml, metric, places),
      /** "ml" or "oz", for a label or a column heading. */
      unit: volumeUnit(metric),
      weight: (lb: number) => formatWeight(lb, metric),
      weightUnit: weightUnit(metric),
      /** Between stored pounds and whatever is being typed. */
      toWeight: (lb: number) => toDisplayWeight(lb, metric),
      fromWeight: (shown: number) => fromDisplayWeight(shown, metric),
      money: (amount: number) => formatMoney(amount, currency),
      /** The other unit, for a field that is stored in millilitres. */
      alsoIn: (ml: number) => alsoIn(ml, metric),
    }),
    [metric, currency]
  );
}
