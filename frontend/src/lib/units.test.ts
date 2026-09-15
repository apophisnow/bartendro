import { describe, it, expect } from "vitest";
import {
  alsoIn,
  formatBac,
  formatLargeVolume,
  formatMoney,
  formatSoberIn,
  formatVolume,
  formatWeight,
  fromDisplayWeight,
  toDisplayWeight,
  volumeUnit,
  weightUnit,
} from "./units";

describe("volumes", () => {
  it("shows ounces by default and millilitres when asked", () => {
    expect(formatVolume(150, false)).toBe("5.1 oz");
    expect(formatVolume(150, true)).toBe("150 ml");
  });

  it("keeps a splash legible rather than rounding it to nothing", () => {
    // A dash of bitters is 0.92 ml. "0.0 oz" is a rounding error with a unit
    // on it, not a measurement.
    expect(formatVolume(0.92, false)).toBe("0.03 oz");
    expect(formatVolume(0.92, true)).toBe("0.9 ml");
  });

  it("drops a pointless trailing zero", () => {
    expect(formatVolume(59.147, false)).toBe("2 oz");
    expect(formatVolume(30, true)).toBe("30 ml");
  });

  it("scales up for a figure covering a whole party", () => {
    expect(formatLargeVolume(4500, true)).toBe("4.5 L");
    expect(formatLargeVolume(900, true)).toBe("900 ml");
    expect(formatLargeVolume(4500, false)).toBe("152 oz");
  });

  it("names the unit for a column heading", () => {
    expect(volumeUnit(false)).toBe("oz");
    expect(volumeUnit(true)).toBe("ml");
  });
});

describe("the conversion hint on a field stored in millilitres", () => {
  it("offers the other unit when the bar reads ounces", () => {
    expect(alsoIn(150, false)).toBe("150 ml is 5.1 oz");
  });

  it("says nothing when the field is already in the unit being read", () => {
    // Otherwise the hint under a millilitre field reads "150 ml is 150 ml".
    expect(alsoIn(150, true)).toBeUndefined();
  });
});

describe("weights", () => {
  it("shows pounds by default and kilos when asked", () => {
    expect(formatWeight(165, false)).toBe("165 lb");
    expect(formatWeight(165, true)).toBe("74.8 kg");
  });

  it("names the unit", () => {
    expect(weightUnit(false)).toBe("lb");
    expect(weightUnit(true)).toBe("kg");
  });

  it("round-trips what somebody typed", () => {
    // Stored in pounds whatever is shown, so a kilo figure has to come back
    // as the same kilo figure rather than drifting each time it is saved.
    for (const kg of [60, 74.8, 100]) {
      expect(toDisplayWeight(fromDisplayWeight(kg, true), true)).toBe(kg);
    }
    for (const lb of [110, 165, 220]) {
      expect(toDisplayWeight(fromDisplayWeight(lb, false), false)).toBe(lb);
    }
  });
});

describe("money", () => {
  it("always shows the pennies", () => {
    // "$1.6" is a typo and "$2" is a different number.
    expect(formatMoney(1.6)).toBe("$1.60");
    expect(formatMoney(2)).toBe("$2.00");
  });

  it("takes whatever symbol the bar counts in", () => {
    expect(formatMoney(1.6, "£")).toBe("£1.60");
    expect(formatMoney(1.6, "€")).toBe("€1.60");
  });

  it("puts a minus before the symbol, not after it", () => {
    expect(formatMoney(-3, "$")).toBe("-$3.00");
  });
});

describe("blood alcohol", () => {
  it("never trims a trailing zero", () => {
    // 0.08 and 0.080 are the same number; "0.08" and "0.1" are not the same
    // claim, and this is the figure people compare against a threshold.
    expect(formatBac(0.08)).toBe("0.080");
    expect(formatBac(0)).toBe("0.000");
    expect(formatBac(0.0421)).toBe("0.042");
  });

  it("says how long in a way somebody at a bar would say it", () => {
    expect(formatSoberIn(0)).toBe("now");
    expect(formatSoberIn(0.5)).toBe("30 min");
    expect(formatSoberIn(2)).toBe("2 hr");
    expect(formatSoberIn(2.5)).toBe("2 hr 30 min");
  });

  it("does not report a time that rounds up to a whole hour as 59 minutes", () => {
    expect(formatSoberIn(1.999)).toBe("2 hr");
  });
});
