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
      /**
       * A bottle, and what is in it. Millilitres whatever the bar reads.
       *
       * The same rule `VolumeInput`'s `alwaysMl` already followed for typing
       * one in, applied to reading one back: 750, 1000 and 375 are numbers
       * printed on labels, and in ounces they are 25.4, 33.8 and 12.7 --
       * figures nobody has seen on a bottle, that round back to 751 and 999.
       * The unit setting is about how the bar reads a *drink*.
       *
       * A drinking glass is not one of these. Its size is what a guest gets
       * told -- "the 12 oz glass you are holding" -- so glassware reads in the
       * bar's unit on both sides of the machine, and only what stocks it is
       * metric.
       */
      bottle: (ml: number) => formatVolume(ml, true),
      /**
       * A night's worth: litres rather than millilitres once it is one.
       *
       * Metric always, because a night's pouring is stock gone out of bottles
       * rather than a drink anybody is holding -- so it reads in the unit the
       * bottles it came from do. `places` survives for callers that still pass
       * it and does nothing.
       */
      largeVolume: (ml: number, places?: number) => formatLargeVolume(ml, true, places),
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
