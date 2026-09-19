import { describe, it, expect } from "vitest";
import { currentRevision } from "./changes";

const stream = (revision: number | null, live = true) => ({ revision, live });

describe("which report of the write count to believe", () => {
  it("prefers the stream while it is connected", () => {
    expect(currentRevision(stream(9), 7)).toBe(9);
  });

  it("falls back to the poll when the stream never connected", () => {
    // A proxy that buffers, or a browser that will not hold one at all.
    expect(currentRevision(stream(null, false), 7)).toBe(7);
  });

  it("falls back to the poll when the stream has dropped", () => {
    // A sleeping tab can hold an EventSource that never delivers again. The
    // number it last gave is not evidence that nothing has happened since.
    expect(currentRevision(stream(9, false), 12)).toBe(12);
  });

  it("does not take the larger of the two", () => {
    // The count is in the server's memory, so a restarted machine counts from
    // zero. A screen holding 37 has to notice that 1 is news.
    expect(currentRevision(stream(1, true), 37)).toBe(1);
    expect(currentRevision(stream(9, false), 1)).toBe(1);
  });

  it("is zero before anything has answered", () => {
    // Which is also what a screen's own data is stamped with on a first load,
    // so nothing is refetched for having started up.
    expect(currentRevision(stream(null, false), undefined)).toBe(0);
  });
});
