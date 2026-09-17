import { describe, it, expect } from "vitest";
import { percentFull } from "./vessels";

describe("percentFull", () => {
  it("is what is left over what it holds", () => {
    expect(percentFull({ capacity_ml: 4000, remaining_ml: 3000 })).toBe(75);
    expect(percentFull({ capacity_ml: 750, remaining_ml: 750 })).toBe(100);
    expect(percentFull({ capacity_ml: 750, remaining_ml: 0 })).toBe(0);
  });

  it("says nothing about a vessel nobody measured", () => {
    // Not 0: unmeasured and empty are different facts, and a bar deciding
    // what to restock needs them apart.
    expect(percentFull({ capacity_ml: 0, remaining_ml: 0 })).toBeNull();
    expect(percentFull({ capacity_ml: 0, remaining_ml: 500 })).toBeNull();
  });

  it("stays inside the bar it is drawn as", () => {
    // A jug topped up past its own capacity is a real thing somebody can say,
    // and a 130% bar is not a thing a screen can draw.
    expect(percentFull({ capacity_ml: 1000, remaining_ml: 1300 })).toBe(100);
    expect(percentFull({ capacity_ml: 1000, remaining_ml: -50 })).toBe(0);
  });
});
