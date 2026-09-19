/**
 * Turning an operator's colour into the ones the stylesheet is built from.
 *
 * The bar picks one colour out of a swatch. Everything else here is derived,
 * because the alternative is asking somebody running a party to also choose a
 * readable text colour to sit on top of it -- which is a question about
 * contrast ratios dressed up as a question about taste.
 *
 * OKLCh rather than hex or HSL, because the rest of the theme is already
 * written in it and because it is perceptual: lightness means the same thing
 * at every hue, so "the same colour, lighter" is a sum rather than a guess.
 * HSL's lightness is not that -- yellow and blue at 50% are nothing like as
 * bright as each other, which is what makes an HSL ramp come out lumpy.
 */

/** `#rgb` or `#rrggbb`, the two spellings a colour input will hand back. */
const HEX = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i;

export interface Oklch {
  /** Perceptual lightness, 0 (black) to 1 (white). */
  l: number;
  /** Chroma. 0 is grey; the sRGB gamut runs out somewhere around 0.37. */
  c: number;
  /** Hue in degrees. Meaningless when chroma is 0, and that is fine. */
  h: number;
}

/** Whether this is something we could actually use. */
export function isColor(hex: string): boolean {
  return HEX.test((hex ?? "").trim());
}

/**
 * A hex colour as OKLCh, or null if it is not one.
 *
 * Null rather than a thrown error or a fallback colour: the caller is building
 * a stylesheet and has a perfectly good answer for "no colour" already -- leave
 * the theme alone. Substituting something here would paint the machine a colour
 * nobody chose.
 */
export function toOklch(hex: string): Oklch | null {
  const match = HEX.exec((hex ?? "").trim());
  if (!match) return null;

  let digits = match[1];
  if (digits.length === 3) digits = digits.replace(/./g, (d) => d + d);

  const [r, g, b] = [0, 2, 4].map((i) => linear(parseInt(digits.slice(i, i + 2), 16) / 255));

  // sRGB to LMS, then the cube roots that make the space perceptual.
  const lc = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const mc = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const sc = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);

  const l = 0.2104542553 * lc + 0.793617785 * mc - 0.0040720468 * sc;
  const a = 1.9779984951 * lc - 2.428592205 * mc + 0.4505937099 * sc;
  const bb = 0.0259040371 * lc + 0.7827717662 * mc - 0.808675766 * sc;

  return {
    l: round(l),
    c: round(Math.sqrt(a * a + bb * bb)),
    h: round(((Math.atan2(bb, a) * 180) / Math.PI + 360) % 360, 2),
  };
}

/** As CSS, which is the only form any of this is wanted in. */
export function css({ l, c, h }: Oklch): string {
  return `oklch(${l} ${c} ${h})`;
}

/**
 * Black or white, whichever can be read on top of this.
 *
 * Decided on OKLCh lightness rather than on a WCAG contrast ratio. The two
 * agree about everything except a narrow band in the middle, and this is the
 * one that stays consistent across hues -- a ratio flips between two adjacent
 * greens that look equally bright, which shows up as a button changing its
 * text colour when the operator nudges the swatch.
 *
 * 0.62 rather than 0.5 because white text on a mid colour goes illegible
 * sooner than black text does; the tipping point is not the middle.
 */
export function readableOn(colour: Oklch): string {
  return colour.l > 0.62 ? "oklch(0.145 0 0)" : "oklch(0.985 0 0)";
}

/**
 * Five colours for a chart, from the one the bar chose.
 *
 * A ramp in lightness at constant hue, rather than five hues around the wheel.
 * The bars are one measurement counted five ways -- they are not five unrelated
 * things -- and a rainbow implies a distinction that is not there. It also
 * keeps the operator's choice recognisable: pick orange and the chart is
 * orange, rather than orange and four strangers.
 *
 * Chroma eases off as the ramp lightens, because a pale colour holding full
 * chroma reads as a different, more acid hue rather than as a lighter one.
 */
export function ramp(colour: Oklch, steps = 5): Oklch[] {
  if (steps < 2) return [colour];
  return Array.from({ length: steps }, (_, i) => {
    const t = i / (steps - 1);
    return {
      l: round(clamp(colour.l + (0.82 - colour.l) * t * 0.75, 0.15, 0.95)),
      c: round(colour.c * (1 - t * 0.45)),
      h: colour.h,
    };
  });
}

function linear(channel: number): number {
  return channel <= 0.04045 ? channel / 12.92 : Math.pow((channel + 0.055) / 1.055, 2.4);
}

function clamp(value: number, low: number, high: number): number {
  return Math.min(high, Math.max(low, value));
}

function round(value: number, places = 4): number {
  const factor = 10 ** places;
  return Math.round(value * factor) / factor;
}
