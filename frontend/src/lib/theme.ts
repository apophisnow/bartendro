import type { DisplayOptions } from "@/types";
import { css, ramp, readableOn, toOklch } from "@/lib/color";

/**
 * The bar's settings, as CSS custom properties.
 *
 * One place where an operator's choice about how the machine *looks* becomes a
 * value the stylesheet can read, rather than a prop threaded down to whichever
 * components happen to care.
 *
 * The distinction is which of the two an option is. A background picture is
 * one element, so `Background` reads the option and styles itself; that is the
 * right shape for it. Card opacity is not an element -- `bg-card` is used in
 * forty places, and a setting that reached some of them and not others would
 * read as a bug rather than as a setting. Anything of that second kind belongs
 * here, on the same design tokens the themes are already built from, so it
 * costs a line rather than a refactor.
 *
 * Returned rather than applied, so the rules can be read and tested without a
 * DOM -- `useThemeVariables` is the half that touches the document.
 */
export function themeVariables(options: Partial<DisplayOptions>): Record<string, string> {
  return {
    "--card-alpha": String(fraction(options.card_opacity, 100)),
    ...primary(options.primary_color),
  };
}

/**
 * The bar's colour, and the four tokens that have to agree with it.
 *
 * All of them or none: an empty string means "take the override off", which is
 * not the same as leaving it out. A machine whose operator picks a colour and
 * then clears it has to go back to the stylesheet's own values, and the only
 * way to say that in CSS is to remove the property -- so every key is always
 * present, and the empty ones are instructions.
 *
 * The chart is included because it is the clearest case of a colour that was
 * chosen by whoever wrote the component -- it was emerald, for no reason -- and
 * the least likely to be noticed as wrong. `--ring` comes along because a focus
 * ring in the old accent around a button in the new one looks like a bug.
 */
function primary(chosen: string | undefined): Record<string, string> {
  const colour = toOklch(chosen ?? "");
  const blank = {
    "--primary": "",
    "--primary-foreground": "",
    "--ring": "",
    ...Object.fromEntries(CHART.map((name) => [name, ""])),
  };
  if (!colour) return blank;

  const shades = ramp(colour, CHART.length);
  return {
    ...blank,
    "--primary": css(colour),
    "--primary-foreground": readableOn(colour),
    "--ring": css(colour),
    ...Object.fromEntries(CHART.map((name, i) => [name, css(shades[i])])),
  };
}

const CHART = ["--chart-1", "--chart-2", "--chart-3", "--chart-4", "--chart-5"];

/**
 * A percentage from the options table as a 0-1 fraction.
 *
 * Clamped, and falling back to the default rather than to zero, because every
 * way this can go wrong ends with the same picture: a nonsense value reaching
 * `oklch(... / X)` makes the whole colour invalid, and invalid means every card
 * on the machine is invisible. A number nobody can read is a reason to draw
 * the screen the normal way, not a reason to stop drawing it.
 */
function fraction(percent: unknown, fallback: number): number {
  const value = Number(percent);
  if (!Number.isFinite(value)) return fallback / 100;
  return Math.min(100, Math.max(0, value)) / 100;
}
