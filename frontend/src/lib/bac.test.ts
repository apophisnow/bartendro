import { describe, it, expect } from "vitest";
import { afterRefusal, assumptionNote, band, hoursUntilUnder, warningFor, LIMIT } from "./bac";

describe("describing a figure", () => {
  it("never tells anybody they are safe, sober, or able to drive", () => {
    // The one property of this whole feature worth a test. A drinks robot
    // must not, at any value, appear to clear somebody to get in a car.
    //
    // "legal" is on the list even though the published chart calls 0.08-0.099
    // the legal limit zone: a tired reader glancing at "legal limit" beside
    // their own number can take it for a clearance, and "over the limit" says
    // the same thing without that reading being available.
    const forbidden = /\b(safe|sober|fine|ok(ay)?|legal|drive|driving)\b/i;
    for (let bac = 0; bac <= 0.45; bac += 0.001) {
      expect(band(bac).label).not.toMatch(forbidden);
      expect(band(bac).effect).not.toMatch(forbidden);
    }
  });

  it("describes what each stage does to a person", () => {
    // Taken from the published chart of effects, so somebody comparing this
    // against whatever they looked up gets the same answer.
    expect(band(0.04).effect).toMatch(/relaxed/i);
    expect(band(0.07).effect).toMatch(/balance/i);
    expect(band(0.09).effect).toMatch(/coordination/i);
    expect(band(0.12).effect).toMatch(/slurred/i);
    expect(band(0.17).effect).toMatch(/vomiting/i);
    expect(band(0.25).effect).toMatch(/consciousness/i);
    expect(band(0.35).effect).toMatch(/emergency/i);
    expect(band(0.45).effect).toMatch(/ambulance/i);
  });

  it("says nothing about effects when there is nothing showing", () => {
    expect(band(0).effect).toBe("");
  });

  it("gets more alarming rather than looping round", () => {
    // Every band above the limit has to be at least as emphatic as the one
    // below it; a scale that softened at the top would be worse than none.
    const weight = (bac: number) => {
      const t = band(bac).tone;
      return (t.includes("red-600") ? 2 : t.includes("red") ? 1 : 0) + (t.includes("bold") ? 1 : 0);
    };
    let last = 0;
    for (let bac = 0; bac <= 0.45; bac += 0.005) {
      const now = weight(bac);
      expect(now).toBeGreaterThanOrEqual(last);
      last = now;
    }
  });

  it("describes nothing as nothing rather than as a low number", () => {
    expect(band(0).label).toBe("nothing showing");
  });

  it("gives every stage its own name", () => {
    const labels = [0, 0.01, 0.04, 0.07, 0.09, 0.12, 0.17, 0.25, 0.35, 0.45].map(
      (b) => band(b).label
    );
    expect(new Set(labels).size).toBe(labels.length);
  });

  it("says something plain about being past the number people know", () => {
    expect(band(0.09).label).toBe("over the limit");
  });

  it("turns red at the legal driving limit and stays red above it", () => {
    // 0.08 is the number nearly every US state uses, and it is what a reader
    // is measuring the figure against whether or not anybody invited them to.
    // A scale that went orange there and saved red for later would tell
    // somebody at 0.10 they were not yet at the serious end.
    expect(band(LIMIT).tone).toContain("red");
    for (let bac = LIMIT; bac <= 0.4; bac += 0.005) {
      expect(band(bac).tone).toContain("red");
    }
  });

  it("is not red below the limit", () => {
    for (let bac = 0; bac < LIMIT - 0.0001; bac += 0.002) {
      expect(band(bac).tone).not.toContain("red");
    }
  });
});

describe("saying what was assumed", () => {
  const stated = { assumed_weight: false, assumed_sex: false, weight_lb: 165, sex: "female" };

  it("says nothing when nothing was assumed", () => {
    expect(assumptionNote(stated, "165 lb")).toBeNull();
  });

  it("names both when neither was given", () => {
    const note = assumptionNote(
      { ...stated, assumed_weight: true, assumed_sex: true, sex: "male" },
      "140 lb"
    );
    expect(note).toBe("Assuming 140 lb and male, because you have not said.");
  });

  it("names only the half that was missing", () => {
    expect(assumptionNote({ ...stated, assumed_weight: true }, "140 lb")).toBe(
      "Assuming 140 lb, because you have not said."
    );
    expect(assumptionNote({ ...stated, assumed_sex: true, sex: "male" }, "165 lb")).toBe(
      "Assuming male, because you have not said."
    );
  });
});

describe("waiting out a cutoff", () => {
  // 0.24 clearing in 16 hours is the server's own 0.015 an hour, recovered
  // from the two numbers it sent rather than restated on this side.
  const over = { bac: 0.24, sober_in_hours: 16 };

  it("says how long until they are back under the line", () => {
    // 0.04 to burn off at 0.015 an hour is about two and a half hours.
    expect(hoursUntilUnder(over, 0.2)).toBeCloseTo(2.667, 2);
  });

  it("says nothing for somebody who is not over it", () => {
    expect(hoursUntilUnder({ bac: 0.05, sober_in_hours: 3.3 }, 0.2)).toBeNull();
    expect(hoursUntilUnder({ bac: 0.2, sober_in_hours: 13.3 }, 0.2)).toBeNull();
  });

  it("says nothing when the bar has no cutoff", () => {
    expect(hoursUntilUnder(over, 0)).toBeNull();
  });

  it("never divides by a zero estimate", () => {
    expect(hoursUntilUnder({ bac: 0, sober_in_hours: 0 }, 0.2)).toBeNull();
  });
});

describe("the bar's warning level", () => {
  it("says nothing until it is passed", () => {
    expect(warningFor(0.05, 0.08, 0.15)).toBeNull();
    expect(warningFor(0.079, 0.08, 0.15)).toBeNull();
  });

  it("speaks at the level itself, as the cutoff does", () => {
    // Both thresholds are "at or over", so a bar setting 0.08 gets a warning
    // at 0.08 rather than at 0.081.
    expect(warningFor(0.08, 0.08, 0.15)).toContain("0.080");
    expect(warningFor(0.08, 0.08, 0.15)).toContain("Estimated at 0.080");
  });

  it("is silent when nobody set a level", () => {
    expect(warningFor(0.2, 0, 0.15)).toBeNull();
  });

  it("gives way to the refusal", () => {
    // Past the cutoff the pour did not happen and the refusal already says
    // the figure. A warning on top would say it again, more softly.
    expect(warningFor(0.15, 0.08, 0.15)).toBeNull();
    expect(warningFor(0.2, 0.08, 0.15)).toBeNull();
  });

  it("still warns when there is no cutoff to give way to", () => {
    // A bar may set one, the other, or both.
    expect(warningFor(0.3, 0.08, 0)).toContain("0.300");
  });

  it("warns above a cutoff that sits below it, since nothing else will", () => {
    // Set the wrong way round -- warn 0.15, cut off 0.08 -- the cutoff
    // refuses first and this is unreachable. Below its own cutoff it stays
    // quiet, which is the only sane reading of the pair.
    expect(warningFor(0.1, 0.15, 0.08)).toBeNull();
  });

  it("says no more than the figure and the line", () => {
    // No advice, no reassurance, and nothing about driving. See `band` on why
    // the wording lives here rather than in a component.
    const said = warningFor(0.09, 0.08, 0.15) ?? "";
    for (const word of ["slow", "drive", "safe", "fine", "should", "water"]) {
      expect(said.toLowerCase()).not.toContain(word);
    }
  });
});

describe("what to do about a refusal", () => {
  it("leaves an ordinary failure alone", () => {
    // An empty bottle, a full glass, a pump that did not answer. Most
    // refusals are one of these and want the error on screen as usual.
    expect(afterRefusal(0.02, 0.15, "no", false)).toBe("elsewhere");
    expect(afterRefusal(0.3, 0, "no", false)).toBe("elsewhere");
  });

  it("tells somebody when the limit is what stopped them", () => {
    expect(afterRefusal(0.15, 0.15, "no", false)).toBe("tell");
    expect(afterRefusal(0.2, 0.15, "told", true)).toBe("tell");
  });

  it("says nothing only when the water actually poured", () => {
    expect(afterRefusal(0.2, 0.15, "quiet", true)).toBe("quiet");
    // Asked for quiet, and no pump holds water: the press would otherwise
    // appear to do nothing at all.
    expect(afterRefusal(0.2, 0.15, "quiet", false)).toBe("tell");
  });

  it("still explains itself when the bar asked for water and a notice", () => {
    expect(afterRefusal(0.2, 0.15, "told", true)).toBe("tell");
    expect(afterRefusal(0.2, 0.15, "told", false)).toBe("tell");
  });
});
