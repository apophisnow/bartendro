import { describe, it, expect } from "vitest";
import { pourRefusal, whyNotPour } from "./pouring";
import type { Session } from "@/types";

/** Nobody, at an unpaired screen, on a bar asking nothing of either. */
const nobody: Session = {
  authenticated: false,
  user: "",
  user_id: 0,
  role: "guest",
  photo: "",
  glass_capacity_ml: 0,
  setup_pending: false,
  setup_taken: false,
  device: "",
  device_name: "",
  control_paired: false,
  devices_required: false,
  has_pin: false,
  pin_verified: false,
};

describe("whether this screen may pour", () => {
  it("lets anybody pour where the bar asks nothing", () => {
    expect(whyNotPour(nobody, false)).toBeNull();
  });

  it("wants a name where nothing pours without one", () => {
    expect(whyNotPour(nobody, true)).toBe("login");
    expect(whyNotPour({ ...nobody, authenticated: true }, true)).toBeNull();
  });

  it("refuses a screen the bar has not been introduced to", () => {
    const strange = { ...nobody, devices_required: true };
    expect(whyNotPour(strange, false)).toBe("unpaired");
    expect(whyNotPour({ ...strange, device: "control" }, false)).toBeNull();
  });

  it("refuses the television on the wall", () => {
    // A dashboard is a screen the bar paired on purpose, and pouring is still
    // not its job.
    const wall = { ...nobody, devices_required: true, device: "display" as const };
    expect(whyNotPour(wall, false)).toBe("display");
  });

  it("says the screen is wrong before it says nobody is logged in", () => {
    // The server checks in this order, and the television is refused whether
    // or not somebody logs in on it -- so that is the useful sentence.
    const wall = { ...nobody, devices_required: true, device: "display" as const };
    expect(whyNotPour(wall, true)).toBe("display");
  });

  it("lets staff pour from any screen at all", () => {
    // A password outranks a cookie: pairing is only ever about the screens
    // nobody has logged into.
    const bartender = {
      ...nobody,
      authenticated: true,
      role: "staff" as const,
      devices_required: true,
    };
    expect(whyNotPour(bartender, true)).toBeNull();
    expect(whyNotPour({ ...bartender, role: "admin" as const }, true)).toBeNull();
  });

  it("does not let a guest past the pairing rule", () => {
    // Authenticated is not authorised. Tapping a glass says who is drinking,
    // not that the television may pour.
    const guest = {
      ...nobody,
      authenticated: true,
      devices_required: true,
      device: "display" as const,
    };
    expect(whyNotPour(guest, true)).toBe("display");
  });
});

describe("what it says to somebody without a name", () => {
  it("points at the reader where there is one", () => {
    expect(pourRefusal("login", true)).toContain("Tap your glass");
  });

  it("does not where there is not", () => {
    // The most annoying kind of wrong advice is the kind somebody will try.
    expect(pourRefusal("login", false)).not.toContain("Tap");
  });
});

describe("the two rules are independent", () => {
  it("refuses an unlogged-in guest at a properly paired control screen", () => {
    // Which is what made the first report confusing: the pairing switch has
    // nothing to say about this one, so turning it either way changes nothing.
    const tablet = { ...nobody, devices_required: true, device: "control" as const };
    expect(whyNotPour(tablet, true)).toBe("login");
    expect(whyNotPour({ ...tablet, devices_required: false }, true)).toBe("login");
  });

  it("refuses a paired screen nobody has to log into", () => {
    const wall = { ...nobody, devices_required: true, device: "display" as const };
    expect(whyNotPour(wall, false)).toBe("display");
  });
});
