import { describe, it, expect } from "vitest";
import { band, assumptionNote } from "./bac";

describe("describing a figure", () => {
  it("never tells anybody they are safe, sober, or able to drive", () => {
    // The one property of this whole feature worth a test. A drinks robot
    // must not, at any value, appear to clear somebody to get in a car.
    const forbidden = /\b(safe|sober|fine|ok(ay)?|legal|drive|driving)\b/i;
    for (let bac = 0; bac <= 0.4; bac += 0.001) {
      expect(band(bac).label).not.toMatch(forbidden);
    }
  });

  it("describes nothing as nothing rather than as a low number", () => {
    expect(band(0).label).toBe("nothing showing");
  });

  it("gets more emphatic as the figure climbs", () => {
    const labels = [0, 0.01, 0.03, 0.06, 0.1, 0.2].map((b) => band(b).label);
    expect(new Set(labels).size).toBe(labels.length);
  });

  it("says something plain about being past the number people know", () => {
    expect(band(0.09).label).toBe("over the usual limit");
  });

  it("colours the top of the range as a warning", () => {
    expect(band(0.2).tone).toContain("red");
    expect(band(0.01).tone).not.toContain("red");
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
