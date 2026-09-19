import { describe, it, expect } from "vitest";
import { asking, shouldShow, shouldAskAgain, tapsHappenHere, tapsHappenOn } from "./welcome";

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

describe("how a machine asks", () => {
  it("asks at once when nothing pours without a name", () => {
    expect(asking(true, false, true)).toBe("now");
  });

  it("waits for a quiet spell when anybody may pour", () => {
    // In front of a menu the machine will happily pour from, the question is
    // an invitation. Putting it up unprompted is just taking the menu away.
    expect(asking(false, false, true)).toBe("when-idle");
  });

  it("has nothing to ask somebody already logged in", () => {
    expect(asking(true, true, true)).toBe("never");
    expect(asking(false, true, true)).toBe("never");
  });

  it("does not ask a bar that reads no tags", () => {
    // "Tap your glass" over a machine with the reader switched off is an
    // instruction nobody can obey, and on a bar that will not pour without a
    // name it is that in front of the menu all evening.
    expect(asking(true, false, false)).toBe("never");
    expect(asking(false, false, false)).toBe("never");
  });
});

/** The overlay's own state, driven the way the component drives it. */
function machine(mustLogin: boolean, reading = true) {
  let waved = false;
  let open = false;
  let inside = false;

  const required = () => asking(mustLogin, inside, reading) === "now";
  const inviting = () => asking(mustLogin, inside, reading) === "when-idle";
  let asked = required();

  return {
    showing: () => shouldShow(open, required(), waved),
    wave() {
      waved = true;
      open = false;
    },
    setLoggedIn(next: boolean) {
      inside = next;
      if (shouldAskAgain(asked, required())) {
        waved = false;
        open = false;
      }
      asked = required();
    },
    /** Left untouched for the bar's idle period. */
    goQuiet() {
      if (required() && waved) waved = false;
      if (inviting() && !open) open = true;
    },
  };
}

describe("an evening at a machine that needs a name", () => {
  it("asks the next person the moment the last one is logged out", () => {
    const bar = machine(true);
    expect(bar.showing()).toBe(true);

    // Somebody waves it away to read the menu, then taps a glass after all.
    bar.wave();
    expect(bar.showing()).toBe(false);
    bar.setLoggedIn(true);
    expect(bar.showing()).toBe(false);

    // The idle clock logs them out. Nothing pours without a name, so the
    // question is up again straight away -- not after another wait, which
    // would leave a machine that cannot pour also refusing to say why.
    bar.setLoggedIn(false);
    expect(bar.showing()).toBe(true);
  });
});

describe("an evening at a machine that pours for anybody", () => {
  it("stays out of the way until the machine is left alone", () => {
    const bar = machine(false);
    expect(bar.showing()).toBe(false);

    bar.goQuiet();
    expect(bar.showing()).toBe(true);
  });

  it("takes no for an answer, and asks the next person anyway", () => {
    const bar = machine(false);
    bar.goQuiet();
    bar.wave();
    expect(bar.showing()).toBe(false);

    // Whoever declined it has walked off. The next one at the bar is worth
    // asking, or their drinks go down as nobody's.
    bar.goQuiet();
    expect(bar.showing()).toBe(true);
  });

  it("does not pounce the moment a guest is logged out", () => {
    // The difference from the other bar, and the whole point of the two
    // modes: here a logout is not an emergency, because the next person can
    // pour regardless. The invitation waits its turn.
    const bar = machine(false);
    bar.setLoggedIn(true);
    bar.setLoggedIn(false);
    expect(bar.showing()).toBe(false);

    bar.goQuiet();
    expect(bar.showing()).toBe(true);
  });
});

describe("a bar that reads no tags", () => {
  it("never puts the overlay up, whatever the pouring rule is", () => {
    // Not even on the machine that will not pour without a name: there it
    // would sit over the menu all evening asking for a tap nothing can take.
    const strict = machine(true, false);
    expect(strict.showing()).toBe(false);
    strict.goQuiet();
    expect(strict.showing()).toBe(false);

    const open = machine(false, false);
    open.goQuiet();
    expect(open.showing()).toBe(false);
  });
});

describe("whether the reader is within reach of this screen", () => {
  it("asks everywhere until the bar says which screen is its own", () => {
    // A tablet nobody paired is still the tablet at the bar.
    expect(tapsHappenHere("", false)).toBe(true);
    expect(tapsHappenHere("control", false)).toBe(true);
  });

  it("asks only the control screen once one is paired", () => {
    expect(tapsHappenHere("control", true)).toBe(true);
    expect(tapsHappenHere("display", true)).toBe(false);
  });

  it("leaves a guest's phone alone", () => {
    // Somebody reading the menu from across the room cannot reach a reader
    // plugged into the machine, and a card telling them to tap a glass is
    // noise over the only thing they wanted.
    expect(tapsHappenHere("", true)).toBe(false);
  });
});

describe("which screen a tap belongs on", () => {
  it("asks at both screens somebody pours from", () => {
    // The shots page is the one this was written for: the idle clock logs a
    // guest out wherever they are standing, and until the overlay was mounted
    // above both screens, being logged out on this one left a page of
    // refusals with nothing listening for the glass that would undo it.
    expect(tapsHappenOn("/")).toBe(true);
    expect(tapsHappenOn("/shots")).toBe(true);
  });

  it("leaves the screens nobody pours at alone", () => {
    // A dashboard on a wall, and the two screens whose whole job is a form
    // somebody is typing into.
    expect(tapsHappenOn("/dashboard")).toBe(false);
    expect(tapsHappenOn("/login")).toBe(false);
    expect(tapsHappenOn("/pair")).toBe(false);
    expect(tapsHappenOn("/admin/dispensers")).toBe(false);
  });
});
