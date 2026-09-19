import { describe, it, expect } from "vitest";
import { isColor, toOklch, css, readableOn, ramp } from "./color";

/** Within a rounding error of the reference conversion. */
const near = (a: number, b: number, slack = 0.005) => Math.abs(a - b) < slack;

describe("reading a colour", () => {
  it("takes both spellings a colour input hands back", () => {
    expect(isColor("#ff8800")).toBe(true);
    expect(isColor("#f80")).toBe(true);
    // A picker that hands the value back without its hash.
    expect(isColor("ff8800")).toBe(true);
    expect(toOklch("#f80")).toEqual(toOklch("#ff8800"));
  });

  it("refuses anything else rather than guessing", () => {
    // The caller's fallback is "leave the theme alone". Inventing a colour
    // here would paint the machine something nobody chose.
    for (const bad of ["", "  ", "#ff88", "rebeccapurple", "#gggggg", "#12345678"]) {
      expect(isColor(bad)).toBe(false);
      expect(toOklch(bad)).toBeNull();
    }
  });

  it("puts the greys where they belong", () => {
    // Black and white are the two fixed points of the space; if these drift,
    // the linearisation is wrong and every other colour is wrong with it.
    const black = toOklch("#000000")!;
    const white = toOklch("#ffffff")!;
    expect(near(black.l, 0)).toBe(true);
    expect(near(white.l, 1)).toBe(true);
    expect(near(black.c, 0)).toBe(true);
    expect(near(white.c, 0)).toBe(true);
  });

  it("agrees with the reference conversion", () => {
    // Values from Ottosson's own sRGB -> OKLab worked examples.
    const red = toOklch("#ff0000")!;
    expect(near(red.l, 0.6279)).toBe(true);
    expect(near(red.c, 0.2577)).toBe(true);
    expect(near(red.h, 29.23, 0.5)).toBe(true);

    const blue = toOklch("#0000ff")!;
    expect(near(blue.l, 0.452)).toBe(true);
    expect(near(blue.h, 264.05, 0.5)).toBe(true);
  });

  it("writes CSS the stylesheet can use", () => {
    expect(css({ l: 0.5, c: 0.1, h: 240 })).toBe("oklch(0.5 0.1 240)");
  });
});

describe("text that can be read on it", () => {
  it("puts dark text on a light colour and light text on a dark one", () => {
    expect(readableOn(toOklch("#ffee00")!)).toBe("oklch(0.145 0 0)");
    expect(readableOn(toOklch("#102030")!)).toBe("oklch(0.985 0 0)");
  });

  it("never returns the colour it was given", () => {
    // A foreground equal to its background is an invisible label, and the
    // operator has no way to know they have caused one.
    for (const hex of ["#000000", "#ffffff", "#7f7f7f", "#ff8800", "#00ff00"]) {
      const colour = toOklch(hex)!;
      expect(readableOn(colour)).not.toBe(css(colour));
    }
  });
});

describe("a chart's worth of it", () => {
  const orange = toOklch("#ff8800")!;

  it("starts at the colour the bar chose", () => {
    expect(ramp(orange)[0]).toEqual(orange);
  });

  it("keeps the hue, so the chart is still that colour", () => {
    for (const step of ramp(orange)) expect(step.h).toBe(orange.h);
  });

  it("climbs in lightness and eases off the chroma", () => {
    const steps = ramp(orange);
    for (let i = 1; i < steps.length; i++) {
      expect(steps[i].l).toBeGreaterThan(steps[i - 1].l);
      expect(steps[i].c).toBeLessThan(steps[i - 1].c);
    }
  });

  it("stays inside a usable band even from an extreme", () => {
    // Black and white are both colours somebody will pick, and neither should
    // produce a chart of five invisible bars.
    for (const hex of ["#000000", "#ffffff"]) {
      for (const step of ramp(toOklch(hex)!)) {
        expect(step.l).toBeGreaterThanOrEqual(0.15);
        expect(step.l).toBeLessThanOrEqual(0.95);
      }
    }
  });

  it("gives back one colour when asked for one", () => {
    expect(ramp(orange, 1)).toEqual([orange]);
  });
});
