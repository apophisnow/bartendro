import { describe, it, expect } from "vitest";
import { shouldShow, shouldAskAgain } from "./welcome";

describe("whether to ask who is pouring", () => {
  it("asks when the bar needs a name and nobody has given one", () => {
    expect(shouldShow(false, true, false)).toBe(true);
  });

  it("stops asking somebody who said they are only reading", () => {
    expect(shouldShow(false, true, true)).toBe(false);
  });

  it("stays out of the way when the bar pours for anybody", () => {
    expect(shouldShow(false, false, false)).toBe(false);
  });

  it("answers a tap whatever the settings say", () => {
    // Somebody held a glass against the reader. That is a question, and it
    // gets an answer even on a machine that never asks for a name.
    expect(shouldShow(true, false, true)).toBe(true);
  });
});

describe("whether waving it away still counts", () => {
  it("forgets it once the machine needs a name again", () => {
    expect(shouldAskAgain(false, true)).toBe(true);
  });

  it("leaves a half-filled form alone while nothing has changed", () => {
    expect(shouldAskAgain(true, true)).toBe(false);
    expect(shouldAskAgain(false, false)).toBe(false);
  });

  it("does not re-ask somebody who has just logged in", () => {
    expect(shouldAskAgain(true, false)).toBe(false);
  });
});

describe("an evening at a machine that needs a name", () => {
  /** The overlay's own state, driven the way the component drives it. */
  function machine() {
    let waved = false;
    let required = true;
    return {
      showing: () => shouldShow(false, required, waved),
      wave: () => {
        waved = true;
      },
      /** Logging in and out is the only thing that moves `required`. */
      setLoggedIn(inside: boolean) {
        const was = required;
        required = !inside;
        if (shouldAskAgain(was, required)) waved = false;
      },
    };
  }

  it("asks the next person after the last one is logged out", () => {
    const bar = machine();
    expect(bar.showing()).toBe(true);

    // Somebody waves it away to read the menu, then taps a glass after all.
    bar.wave();
    expect(bar.showing()).toBe(false);
    bar.setLoggedIn(true);
    expect(bar.showing()).toBe(false);

    // They wander off and the idle clock logs them out. The machine has
    // changed hands, so the wave-away they made stops counting -- without
    // this the next person inherits a cleared screen and pours on their tab.
    bar.setLoggedIn(false);
    expect(bar.showing()).toBe(true);
  });
});
