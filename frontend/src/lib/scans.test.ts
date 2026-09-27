import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { hears, listensToReader, setListensToReader, sourceOf } from "./scans";

describe("who acts on a tap", () => {
  it("is the counter, for the reader on the machine", () => {
    expect(hears("guest", "reader", true)).toBe(true);
  });

  it("is never the counter, for a phone entering glasses", () => {
    expect(hears("guest", "staff", true)).toBe(false);
    expect(hears("guest", "staff", false)).toBe(false);
  });

  it("is always a staff page, for a staff scan", () => {
    expect(hears("staff", "staff", false)).toBe(true);
  });

  it("is a staff page for the reader too, unless it was told not to be", () => {
    expect(hears("staff", "reader", true)).toBe(true);
    expect(hears("staff", "reader", false)).toBe(false);
  });
});

describe("where a tap came from", () => {
  it("is what the frame says", () => {
    expect(sourceOf({ source: "staff" })).toBe("staff");
    expect(sourceOf({ source: "reader" })).toBe("reader");
  });

  it("is the reader, from a server too old to say", () => {
    expect(sourceOf({})).toBe("reader");
  });
});

describe("listening to the reader", () => {
  // The suite runs without a DOM, so a store of our own stands in for the
  // browser's.
  beforeEach(() => {
    const held = new Map<string, string>();
    vi.stubGlobal("window", {
      localStorage: {
        getItem: (k: string) => held.get(k) ?? null,
        setItem: (k: string, v: string) => void held.set(k, v),
      },
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("is on until somebody turns it off", () => {
    expect(listensToReader()).toBe(true);
  });

  it("is on in a browser that will not keep anything", () => {
    vi.stubGlobal("window", {
      localStorage: {
        getItem: () => {
          throw new Error("blocked");
        },
      },
    });
    expect(listensToReader()).toBe(true);
  });

  it("stays off once turned off, in this browser", () => {
    setListensToReader(false);
    expect(listensToReader()).toBe(false);
    setListensToReader(true);
    expect(listensToReader()).toBe(true);
  });
});
