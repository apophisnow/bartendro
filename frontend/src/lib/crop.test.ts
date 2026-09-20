import { describe, it, expect } from "vitest";
import {
  clampOffset,
  fillScale,
  fitScale,
  hasAlpha,
  outputSize,
  sourceRect,
  zoomRange,
  MAX_OUTPUT_EDGE,
} from "./crop";

const SQUARE = { width: 280, height: 280 };
/** A bottle shot: taller than it is wide, which is most of what gets uploaded. */
const TALL = { width: 600, height: 1200 };

describe("fitScale and fillScale", () => {
  it("fit puts the whole picture inside, fill covers the frame", () => {
    // The tall one: 280/1200 shows all of it, 280/600 covers the square and
    // loses the top and bottom.
    expect(fitScale(SQUARE, TALL)).toBeCloseTo(280 / 1200);
    expect(fillScale(SQUARE, TALL)).toBeCloseTo(280 / 600);
  });

  it("are the same scale for a picture already the frame's shape", () => {
    const square = { width: 500, height: 500 };
    expect(fitScale(SQUARE, square)).toBeCloseTo(fillScale(SQUARE, square));
  });

  it("answers 1 for a picture that has not loaded", () => {
    // naturalWidth is 0 until it has, and dividing by it would put Infinity
    // into the zoom before anybody touched anything.
    expect(fitScale(SQUARE, { width: 0, height: 0 })).toBe(1);
    expect(fillScale(SQUARE, { width: 0, height: 0 })).toBe(1);
  });
});

describe("zoomRange", () => {
  it("reaches below the size that fits", () => {
    // Which is the cut-out case: a small thing standing in an empty square.
    const { min, max } = zoomRange(SQUARE, TALL);

    expect(min).toBeLessThan(fitScale(SQUARE, TALL));
    expect(max).toBeGreaterThan(fillScale(SQUARE, TALL));
  });
});

describe("clampOffset", () => {
  it("will not let a picture larger than the frame show a gap", () => {
    const zoom = fillScale(SQUARE, TALL);
    // 1200 * (280/600) = 560 tall in a 280 frame, so 140 either way.
    expect(clampOffset({ x: 0, y: 500 }, SQUARE, TALL, zoom)).toEqual({ x: 0, y: 140 });
    expect(clampOffset({ x: 0, y: -500 }, SQUARE, TALL, zoom)).toEqual({ x: 0, y: -140 });
    // Nothing spare across, so it cannot move that way at all.
    expect(clampOffset({ x: 90, y: 0 }, SQUARE, TALL, zoom).x).toBe(0);
  });

  it("will not let a picture smaller than the frame leave it", () => {
    // 600x1200 at a tenth is 60x120 inside 280: room to stand it anywhere,
    // but not to push it out of the square.
    const inside = clampOffset({ x: 999, y: -999 }, SQUARE, TALL, 0.1);

    expect(inside).toEqual({ x: 110, y: -80 });
  });

  it("leaves an offset that is already within reach alone", () => {
    expect(clampOffset({ x: 12, y: -30 }, SQUARE, TALL, 0.1)).toEqual({ x: 12, y: -30 });
  });
});

describe("sourceRect", () => {
  it("is the middle of the picture when nothing has been moved", () => {
    const rect = sourceRect(SQUARE, TALL, fillScale(SQUARE, TALL), { x: 0, y: 0 });

    // The full width, and the middle 600 of the 1200.
    expect(rect).toEqual({ x: 0, y: 300, width: 600, height: 600 });
  });

  it("follows the picture the other way", () => {
    // Dragging the picture down by 70 frame pixels brings what was above it
    // into view, so the window moves up.
    const zoom = fillScale(SQUARE, TALL);
    const moved = sourceRect(SQUARE, TALL, zoom, { x: 0, y: 70 });

    expect(moved.y).toBeCloseTo(300 - 70 / zoom);
  });

  it("falls outside the picture once it is zoomed out past fitting", () => {
    // Not an error: that space is the transparent padding a cut-out wants,
    // and drawImage clips the source to the image to produce it.
    const rect = sourceRect(SQUARE, TALL, fitScale(SQUARE, TALL) * 0.5, { x: 0, y: 0 });

    expect(rect.x).toBeLessThan(0);
    expect(rect.width).toBeGreaterThan(TALL.width);
  });
});

describe("outputSize", () => {
  it("writes a crop at its own size", () => {
    expect(outputSize({ width: 300, height: 300 })).toEqual({ width: 300, height: 300 });
  });

  it("caps the long edge where the server does", () => {
    expect(outputSize({ width: 4000, height: 2000 })).toEqual({
      width: MAX_OUTPUT_EDGE,
      height: MAX_OUTPUT_EDGE / 2,
    });
  });

  it("never rounds an edge away to nothing", () => {
    expect(outputSize({ width: 0.2, height: 0.2 })).toEqual({ width: 1, height: 1 });
  });
});

describe("hasAlpha", () => {
  it("is false for a photograph", () => {
    expect(hasAlpha([1, 2, 3, 255, 4, 5, 6, 255])).toBe(false);
  });

  it("is true for one see-through pixel", () => {
    // One is enough, and it is usually the corner: a cut-out saved as a JPEG
    // is the thing this exists to avoid.
    expect(hasAlpha([1, 2, 3, 255, 4, 5, 6, 254])).toBe(true);
  });

  it("is false for nothing at all", () => {
    expect(hasAlpha([])).toBe(false);
  });
});
