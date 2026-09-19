import { describe, it, expect } from "vitest";
import { themeVariables } from "./theme";

const alpha = (opts: Parameters<typeof themeVariables>[0]) => themeVariables(opts)["--card-alpha"];

describe("the bar's settings as CSS variables", () => {
  it("turns a percentage into a fraction", () => {
    expect(alpha({ card_opacity: 100 })).toBe("1");
    expect(alpha({ card_opacity: 70 })).toBe("0.7");
    expect(alpha({ card_opacity: 0 })).toBe("0");
  });

  it("falls back to solid when the option has not arrived yet", () => {
    // Display options are fetched, so the first render has none of them. A
    // card that starts invisible and fades in is worse than one that starts
    // right and stays.
    expect(alpha({})).toBe("1");
    expect(alpha({ card_opacity: undefined })).toBe("1");
  });

  it("draws the screen the normal way rather than not at all", () => {
    // Anything unreadable ends the same way: an invalid colour, and every
    // card on the machine invisible. So nonsense means solid, not zero.
    expect(alpha({ card_opacity: NaN })).toBe("1");
    expect(alpha({ card_opacity: "nonsense" as unknown as number })).toBe("1");
  });

  it("clamps rather than trusting the table", () => {
    expect(alpha({ card_opacity: 140 })).toBe("1");
    expect(alpha({ card_opacity: -20 })).toBe("0");
  });
});

describe("the bar's own colour", () => {
  const vars = (primary_color?: string) => themeVariables({ primary_color });

  it("paints the primary, its text, the ring and the chart", () => {
    const set = vars("#ff8800");
    expect(set["--primary"]).toMatch(/^oklch\(/);
    expect(set["--primary-foreground"]).toMatch(/^oklch\(/);
    expect(set["--ring"]).toBe(set["--primary"]);
    for (const n of [1, 2, 3, 4, 5]) expect(set[`--chart-${n}`]).toMatch(/^oklch\(/);
  });

  it("names every key even when there is no colour, so a cleared one comes off", () => {
    // The hook removes a property whose value is empty. Leaving the key out
    // instead would leave the last colour painted on with no way back.
    const none = vars("");
    for (const key of ["--primary", "--primary-foreground", "--ring", "--chart-1"]) {
      expect(key in none).toBe(true);
      expect(none[key]).toBe("");
    }
    expect(vars(undefined)["--primary"]).toBe("");
  });

  it("leaves the theme alone rather than guessing at nonsense", () => {
    expect(vars("not a colour")["--primary"]).toBe("");
    expect(vars("#12345")["--primary"]).toBe("");
  });

  it("keeps the card opacity independent of it", () => {
    // Two settings, one map. Changing a colour must not quietly reset the
    // other, which is the failure mode of building this per-feature.
    const both = themeVariables({ primary_color: "#ff8800", card_opacity: 60 });
    expect(both["--card-alpha"]).toBe("0.6");
    expect(both["--primary"]).toMatch(/^oklch\(/);
  });
});
