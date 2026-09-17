import { describe, it, expect } from "vitest";
import {
  article,
  busiest,
  bucketLabel,
  describePeriod,
  height,
  labelled,
  peak,
  timeAgo,
  MIN_CEILING,
} from "./dashboard";
import type { Bucket } from "@/types";

const bucket = (at: number, count: number): Bucket => ({ at, count, volume_ml: count * 90 });

describe("scaling the columns", () => {
  it("never divides by nothing", () => {
    // An empty chart still gets drawn, and 0/0 is a blank page.
    expect(peak([])).toBe(MIN_CEILING);
    expect(peak([bucket(0, 0), bucket(1, 0)])).toBe(MIN_CEILING);
  });

  it("measures against the tallest column", () => {
    expect(peak([bucket(0, 3), bucket(1, 7), bucket(2, 1)])).toBe(7);
    expect(height(7, 7)).toBe(100);
    expect(height(0, 7)).toBe(0);
  });

  it("does not let a single drink fill the whole chart", () => {
    // Scaled to the busiest column alone, one drink is 100% -- a heaving bar
    // rather than one drink, and a frame that changes shape dramatically
    // between the first drink and the second.
    const quiet = [bucket(0, 1), bucket(1, 0), bucket(2, 0)];
    expect(height(1, peak(quiet))).toBeLessThanOrEqual(30);
    expect(height(1, peak(quiet))).toBeGreaterThan(0);
  });

  it("stops holding the ceiling up once the night is busy", () => {
    const busy = Array.from({ length: 6 }, (_, i) => bucket(i, 20));
    expect(peak(busy)).toBe(20);
    expect(height(20, peak(busy))).toBe(100);
  });

  it("is proportion and nothing else", () => {
    // What keeps a lonely drink visible is a floor in pixels, set where the
    // chart is drawn -- the same series is rendered at two heights, and a
    // percentage floor would mean two different answers.
    expect(height(1, 300)).toBe(0);
    expect(height(150, 300)).toBe(50);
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

describe("timeAgo", () => {
  const now = 1_700_000_000;

  it("calls anything in the last minute just now", () => {
    expect(timeAgo(now, now)).toBe("just now");
    expect(timeAgo(now - 44, now)).toBe("just now");
  });

  it("does not say 1 minutes", () => {
    expect(timeAgo(now - 60, now)).toBe("a minute ago");
  });

  it("counts minutes, then hours, then days", () => {
    expect(timeAgo(now - 120, now)).toBe("2 minutes ago");
    expect(timeAgo(now - 3600, now)).toBe("an hour ago");
    expect(timeAgo(now - 3 * 3600, now)).toBe("3 hours ago");
    expect(timeAgo(now - 25 * 3600, now)).toBe("yesterday");
    expect(timeAgo(now - 72 * 3600, now)).toBe("3 days ago");
  });

  it("treats a clock a little ahead of the machine as now", () => {
    // Two browsers and a Pi, none of them agreeing to the second. A drink
    // poured "in three seconds" is a drink poured just now.
    expect(timeAgo(now + 3, now)).toBe("just now");
  });
});

describe("article", () => {
  it("picks the one that reads aloud", () => {
    expect(article("Tequila Sunrise")).toBe("a");
    expect(article("Old Fashioned")).toBe("an");
    expect(article(" Espresso Martini")).toBe("an");
  });
});
