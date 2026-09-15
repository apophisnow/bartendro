import { describe, it, expect } from "vitest";
import { busiest, bucketLabel, describePeriod, height, labelled, peak } from "./dashboard";
import type { Bucket } from "@/types";

const bucket = (at: number, count: number): Bucket => ({ at, count, volume_ml: count * 90 });

describe("scaling the columns", () => {
  it("never divides by nothing", () => {
    // An empty chart still gets drawn, and 0/0 is a blank page.
    expect(peak([])).toBe(1);
    expect(peak([bucket(0, 0), bucket(1, 0)])).toBe(1);
  });

  it("measures against the tallest column", () => {
    expect(peak([bucket(0, 3), bucket(1, 7), bucket(2, 1)])).toBe(7);
    expect(height(7, 7)).toBe(100);
    expect(height(0, 7)).toBe(0);
  });

  it("gives one lonely drink a bar you can actually see", () => {
    // Against a busy hour, one drink is under half a percent -- which draws
    // as nothing, and "quiet" then looks identical to "closed". The empty
    // buckets are sent precisely so those two can be told apart.
    expect(height(1, 300)).toBeGreaterThanOrEqual(4);
    expect(height(0, 300)).toBe(0);
  });
});

describe("labelling the axis", () => {
  it("labels every column when they all fit", () => {
    const series = [bucket(0, 1), bucket(1, 2), bucket(2, 3)];
    expect(labelled(series, 10)).toEqual(new Set([0, 1, 2]));
  });

  it("always labels the most recent column", () => {
    // Counted back from the end rather than forward from the start: the
    // right-hand column is the one anybody looks at, and stepping from the
    // left leaves it blank most of the time.
    const series = Array.from({ length: 90 }, (_, i) => bucket(i, i));
    const keep = labelled(series, 6);
    expect(keep.has(89)).toBe(true);
  });

  it("always labels the first, so the chart says where it starts", () => {
    const series = Array.from({ length: 90 }, (_, i) => bucket(i, i));
    expect(labelled(series, 6).has(0)).toBe(true);
  });

  it("thins them to roughly the room available", () => {
    const series = Array.from({ length: 90 }, (_, i) => bucket(i, i));
    const keep = labelled(series, 6);
    expect(keep.size).toBeLessThanOrEqual(8);
    expect(keep.size).toBeGreaterThan(1);
  });

  it("copes with an empty chart", () => {
    expect(labelled([], 6).size).toBe(0);
  });
});

describe("the busiest slice", () => {
  it("finds the fullest one", () => {
    const series = [bucket(0, 2), bucket(1, 9), bucket(2, 4)];
    expect(busiest(series)?.at).toBe(1);
  });

  it("says nothing rather than naming an empty hour", () => {
    // Otherwise a night where nobody drank reports its best hour as 9 pm.
    expect(busiest([bucket(0, 0), bucket(1, 0)])).toBeNull();
    expect(busiest([])).toBeNull();
  });

  it("keeps the earlier of two equally busy slices", () => {
    const series = [bucket(0, 5), bucket(1, 5)];
    expect(busiest(series)?.at).toBe(0);
  });
});

describe("labels", () => {
  it("shows an hour as a clock and a day as a date", () => {
    const at = Math.floor(new Date(2026, 8, 15, 21, 0, 0).getTime() / 1000);
    expect(bucketLabel(at, "hour")).toMatch(/9|21/);
    expect(bucketLabel(at, "day")).toMatch(/15/);
  });

  it("describes a period the way the buttons do", () => {
    expect(describePeriod(0)).toBe("all time");
    expect(describePeriod(6)).toBe("6 hours");
    expect(describePeriod(24)).toBe("24 hours");
    expect(describePeriod(24 * 7)).toBe("7 days");
    expect(describePeriod(24 * 30)).toBe("30 days");
  });
});
