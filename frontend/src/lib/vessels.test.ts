import { describe, it, expect } from "vitest";
import {
  filledAgo,
  isDescribed,
  percentFull,
  pricePerMl,
  stampedRate,
  vesselNames,
} from "./vessels";

describe("percentFull", () => {
  it("is what is left over what it holds", () => {
    expect(percentFull({ capacity_ml: 4000, remaining_ml: 3000, filled_ml: 4000 })).toBe(75);
    expect(percentFull({ capacity_ml: 750, remaining_ml: 750, filled_ml: 750 })).toBe(100);
  });

  it("is 0% for one that was poured dry", () => {
    // Emptied is a real answer, and the fill it was measured from is what
    // says so.
    expect(percentFull({ capacity_ml: 750, remaining_ml: 0, filled_ml: 750 })).toBe(0);
  });

  it("says nothing about a vessel nobody measured", () => {
    // Not 0: unmeasured and empty are different facts, and a bar deciding
    // what to restock needs them apart.
    expect(percentFull({ capacity_ml: null, remaining_ml: 0, filled_ml: 0 })).toBeNull();
    expect(percentFull({ capacity_ml: null, remaining_ml: 500, filled_ml: 0 })).toBeNull();
    // 0 is what the column held before it could be null, and an older machine
    // can still send it. It has always meant the same thing.
    expect(percentFull({ capacity_ml: 0, remaining_ml: 500, filled_ml: 0 })).toBeNull();
  });

  it("says nothing about one that has a size but has never been filled", () => {
    // The jug stood on a pump before anybody said how big it was, and given a
    // shape afterwards. It has a capacity now and still no fill, and "0%"
    // would report the bar as out of something it has never poured.
    expect(percentFull({ capacity_ml: 828, remaining_ml: 0, filled_ml: 0 })).toBeNull();
  });

  it("stays inside the bar it is drawn as", () => {
    // A jug topped up past its own capacity is a real thing somebody can say,
    // and a 130% bar is not a thing a screen can draw.
    expect(percentFull({ capacity_ml: 1000, remaining_ml: 1300, filled_ml: 1300 })).toBe(100);
    expect(percentFull({ capacity_ml: 1000, remaining_ml: -50, filled_ml: 1000 })).toBe(0);
  });
});

describe("vesselNames", () => {
  const jar = { label: "", type_name: "1 L Mason", nfc_uid: "04A1B2" };

  it("leads with the shape and trails the tag", () => {
    // Which is the point: standing at pump 5, "1 L Mason" is the thing you
    // can see and go and fetch another of. "04A1B2" is not.
    expect(vesselNames(jar)).toEqual({ lead: "1 L Mason", trail: "04A1B2" });
  });

  it("trails a written label rather than the number", () => {
    expect(vesselNames({ ...jar, label: "gin 2" })).toEqual({
      lead: "1 L Mason",
      trail: "gin 2",
    });
  });

  it("falls back to the mark alone when there is no shape", () => {
    expect(vesselNames({ ...jar, type_name: "" })).toEqual({ lead: "04A1B2", trail: "" });
    expect(vesselNames({ label: "the big jug", type_name: "", nfc_uid: "04A1B2" })).toEqual({
      lead: "the big jug",
      trail: "",
    });
  });
});

describe("filledAgo", () => {
  const now = 1_700_000_000;
  const hoursAgo = (h: number) => now - h * 3600;

  it("counts in hours through the first day and in days after it", () => {
    expect(filledAgo(hoursAgo(3), now)).toBe("filled 3h ago");
    expect(filledAgo(hoursAgo(23), now)).toBe("filled 23h ago");
    expect(filledAgo(hoursAgo(30), now)).toBe("filled 1d ago");
    expect(filledAgo(hoursAgo(72), now)).toBe("filled 3d ago");
  });

  it("says just now for anything inside the hour", () => {
    // Somebody who has this minute stood a jug on a pump does not need to be
    // told how long ago that was.
    expect(filledAgo(now, now)).toBe("filled just now");
    expect(filledAgo(hoursAgo(0.9), now)).toBe("filled just now");
  });

  it("says never rather than dating a fill that has not happened", () => {
    // 0 is the server's "no fill recorded", and arithmetic on it dates the
    // jug to 1970.
    expect(filledAgo(0, now)).toBe("never filled");
  });
});

describe("pricePerMl", () => {
  const eagle = { bottle_ml: 750, bottle_cost: 30 };

  it("divides the catalogue bottle by what it holds", () => {
    expect(pricePerMl(eagle)).toBeCloseTo(0.04);
  });

  it("prices a part fill as a part of the bottle", () => {
    // The bug: 500 of a 750 ml bottle used to go in at the whole 30.
    expect(500 * pricePerMl(eagle)!).toBeCloseTo(20);
  });

  it("still prices a whole bottle as a whole bottle", () => {
    expect(750 * pricePerMl(eagle)!).toBeCloseTo(30);
  });

  it("says nothing where nobody has priced it", () => {
    expect(pricePerMl({ bottle_ml: 750, bottle_cost: 0 })).toBeNull();
    expect(pricePerMl(null)).toBeNull();
    expect(pricePerMl(undefined)).toBeNull();
  });
});

describe("stampedRate", () => {
  it("is what the vessel was filled at, not what the catalogue says now", () => {
    // The whole mechanism: 3000 ml that cost 120 is 0.04 a millilitre for as
    // long as it is standing there, whatever the gin is re-priced to.
    expect(stampedRate({ cost: 120, filled_ml: 3000 })).toBeCloseTo(0.04);
  });

  it("says nothing about a vessel nobody has filled or priced", () => {
    expect(stampedRate({ cost: 0, filled_ml: 0 })).toBeNull();
    expect(stampedRate({ cost: 0, filled_ml: 750 })).toBeNull();
    expect(stampedRate({ cost: 30, filled_ml: 0 })).toBeNull();
  });
});

describe("isDescribed", () => {
  const nothing = { capacity_ml: null, nfc_uid: "", type_id: 0 };

  it("says nothing about the bottle a bar loaded by picking an ingredient", () => {
    // The whole point. Every pump holding something has a vessel under it now,
    // and a bar that tags nothing and measures nothing must not start seeing
    // one -- the card it had is the card it keeps.
    expect(isDescribed(nothing)).toBe(false);
  });

  it("notices a size, which is what starts the counting", () => {
    expect(isDescribed({ ...nothing, capacity_ml: 750 })).toBe(true);
  });

  it("and reads a 0 the same as a null, because it means the same thing", () => {
    // What the column held before it could say "unmeasured" outright.
    expect(isDescribed({ ...nothing, capacity_ml: 0 })).toBe(false);
  });

  it("notices a tag, because that is a bottle somebody can go and find", () => {
    expect(isDescribed({ ...nothing, nfc_uid: "04A1" })).toBe(true);
  });

  it("notices a shape, which is somebody saying what the thing is", () => {
    expect(isDescribed({ ...nothing, type_id: 3 })).toBe(true);
  });

  it("and a size alone leaves nothing to head the block with", () => {
    // The pair that made the bug visible. A size is enough to draw the bottle
    // block, and `vesselNames` has nothing to put in it -- no shape, no label,
    // no tag -- so the card came out headed "750 ml " and stopped. The server
    // no longer lends a size to a bottle nobody described, which is what makes
    // this combination unreachable; asserted together so that if one of the
    // two ever comes back, this says which.
    const sizeOnly = { ...nothing, capacity_ml: 750 };
    expect(isDescribed(sizeOnly)).toBe(true);
    expect(vesselNames({ label: "", type_name: "", nfc_uid: "" })).toEqual({
      lead: "",
      trail: "",
    });
  });
});
