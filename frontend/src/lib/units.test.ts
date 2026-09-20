import { describe, it, expect } from "vitest";
import {
  alsoIn,
  fromDisplayVolume,
  toDisplayVolume,
  volumeEdit,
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

  it("cannot express a bottle size in ounces", () => {
    // Why the bottle-size fields are pinned to millilitres -- see `alwaysMl`
    // on VolumeInput. A 750 shows as 25.4, and 25.4 is 751: the number on the
    // label cannot be typed at all, and what can be typed is not it.
    expect(toDisplayVolume(750, false)).toBe(25.4);
    expect(volumeEdit(25.4, 0, false)).toBe(751);

    expect(volumeEdit(toDisplayVolume(375, false), 0, false)).toBe(376);
    expect(volumeEdit(toDisplayVolume(700, false), 0, false)).toBe(701);

    // In millilitres it is the number on the label, there and back.
    for (const ml of [750, 1000, 375, 700]) {
      expect(volumeEdit(toDisplayVolume(ml, true), 0, true)).toBe(ml);
    }
  });

  it("can be asked for a tenth of an ounce", () => {
    // One 44 ml pour is 1.49 oz, and a whole-ounce "1 oz" beside a bottle
    // nobody has measured reads as the last of it.
    expect(formatLargeVolume(44, false)).toBe("1 oz");
    expect(formatLargeVolume(44, false, 1)).toBe("1.5 oz");
    // Millilitres are already finer than the question, so asking changes
    // nothing there.
    expect(formatLargeVolume(44, true, 1)).toBe("44 ml");
  });

  it("names the unit for a column heading", () => {
    expect(volumeUnit(false)).toBe("oz");
    expect(volumeUnit(true)).toBe("ml");
  });
});

describe("editing a field that is stored in millilitres", () => {
  it("shows the stored figure in whichever unit the bar reads", () => {
    expect(toDisplayVolume(150, false)).toBe(5.1);
    expect(toDisplayVolume(150, true)).toBe(150);
    expect(toDisplayVolume(44, false)).toBe(1.5);
  });

  it("gives a small amount the places it needs to be settable", () => {
    // A tenth of an ounce is 3 ml. At one decimal place a 10 ml test dispense
    // reads 0.3 oz and its neighbours are 9 ml and 12 ml -- so 10 ml is not a
    // value an operator in ounces could choose at all.
    expect(toDisplayVolume(10, false)).toBe(0.34);
    expect(fromDisplayVolume(0.34, false)).toBe(10);
    expect(toDisplayVolume(15, false)).toBe(0.51);
    expect(fromDisplayVolume(0.51, false)).toBe(15);
  });

  it("stores the nearest whole millilitre for anything typed in ounces", () => {
    // The machine meters in whole millilitres and every stored size is an
    // integer, so an ounce figure is resolved once, here, rather than left as
    // a fraction for a pump driver to truncate later in its own way.
    expect(fromDisplayVolume(1.5, false)).toBe(44); // 44.36 -> 44
    expect(fromDisplayVolume(5.1, false)).toBe(151); // 150.82 -> 151
    expect(fromDisplayVolume(5.2, false)).toBe(154); // 153.78 -> 154
    expect(fromDisplayVolume(2, false)).toBe(59); // 59.15 -> 59
    expect(fromDisplayVolume(0.51, false)).toBe(15); // 15.08 -> 15, rounding down
  });

  it("never stores a fraction of a millilitre, at any input", () => {
    for (let oz = 0; oz <= 60; oz += 0.1) {
      const stored = fromDisplayVolume(Number(oz.toFixed(1)), false);
      expect(Number.isInteger(stored)).toBe(true);
    }
  });

  it("stores millilitres unchanged when that is what was typed", () => {
    expect(fromDisplayVolume(150, true)).toBe(150);
  });

  it("round-trips the displayed number exactly, which is what stops drift", () => {
    // 150 ml shows as 5.1 oz and 5.1 oz stores as 151 -- so the stored figure
    // is NOT what round-trips. What has to is the number on screen: a form
    // that writes only when the displayed number changes can then be clicked
    // through all day without walking a calibrated pour size.
    for (const shown of [0.34, 0.51, 1, 1.5, 2, 2.5, 4, 5.1, 6.8, 10, 33.8]) {
      expect(toDisplayVolume(fromDisplayVolume(shown, false), false)).toBe(shown);
    }
    for (const shown of [30, 44, 45, 150, 750, 1000]) {
      expect(toDisplayVolume(fromDisplayVolume(shown, true), true)).toBe(shown);
    }
  });

  it("round-trips every serving size the presets offer", () => {
    for (const ml of [5, 10, 15, 20, 30, 44, 45, 59, 60, 90, 120, 150, 180, 250]) {
      const shown = toDisplayVolume(ml, false);
      expect(toDisplayVolume(fromDisplayVolume(shown, false), false)).toBe(shown);
    }
  });
});

describe("finishing an edit to a volume field", () => {
  it("writes nothing when the number on screen did not change", () => {
    // The bug this exists for: 150 ml shows as 5.1 oz, 5.1 oz stores as 151.
    // Tabbing through a settings page would otherwise creep every pour size.
    expect(volumeEdit(5.1, 150, false)).toBeNull();
    expect(volumeEdit(1.5, 44, false)).toBeNull();
    expect(volumeEdit(150, 150, true)).toBeNull();
  });

  it("writes what they meant when they did change it", () => {
    expect(volumeEdit(5.2, 150, false)).toBe(154);
    expect(volumeEdit(2, 44, false)).toBe(59);
    expect(volumeEdit(200, 150, true)).toBe(200);
  });

  it("leaves a settings page alone however many times it is opened", () => {
    // Every stored value the machine ships with, tabbed through repeatedly.
    for (const stored of [15, 30, 44, 45, 59, 60, 90, 120, 150, 250, 750, 1000]) {
      let ml = stored;
      for (let i = 0; i < 20; i++) {
        const next = volumeEdit(toDisplayVolume(ml, false), ml, false);
        expect(next).toBeNull();
        ml = next ?? ml;
      }
      expect(ml).toBe(stored);
    }
  });
});

describe("the caption beside a field being edited in ounces", () => {
  it("says what the machine will actually be told", () => {
    expect(alsoIn(150, false)).toBe("150 ml");
  });

  it("says nothing when the box already shows millilitres", () => {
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
