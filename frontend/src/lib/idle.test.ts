import { describe, it, expect } from "vitest";
import { shouldForget, pollInterval, ACTIVITY_EVENTS } from "./idle";

describe("forgetting a guest who walked away", () => {
  it("keeps them while they are still doing things", () => {
    expect(shouldForget(0, 30)).toBe(false);
    expect(shouldForget(29_999, 30)).toBe(false);
  });

  it("forgets them once the bar's limit is up", () => {
    expect(shouldForget(30_000, 30)).toBe(true);
    expect(shouldForget(120_000, 30)).toBe(true);
  });

  it("never forgets anybody when the bar has turned it off", () => {
    // 0 is how a bar says "leave them logged in".
    expect(shouldForget(10 ** 9, 0)).toBe(false);
    expect(shouldForget(10 ** 9, -1)).toBe(false);
  });

  it("does not forget everybody when the setting is nonsense", () => {
    // A missing or unparsed option must fail towards leaving people alone,
    // not towards logging out mid-drink.
    expect(shouldForget(10 ** 9, NaN)).toBe(false);
    expect(shouldForget(10 ** 9, Infinity)).toBe(false);
  });
});

describe("how often to check", () => {
  it("is a fraction of the limit, so the overshoot is small", () => {
    expect(pollInterval(30)).toBe(3000);
    expect(pollInterval(300)).toBe(30_000);
  });

  it("never spins on a very short limit", () => {
    expect(pollInterval(1)).toBe(1000);
    expect(pollInterval(0.5)).toBe(1000);
  });
});

describe("what counts as being there", () => {
  it("includes scrolling, which is what reading a menu is", () => {
    expect(ACTIVITY_EVENTS).toContain("scroll");
    expect(ACTIVITY_EVENTS).toContain("touchmove");
  });
});
