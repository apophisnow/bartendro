import { describe, it, expect } from "vitest";
import { sharedPicture, soleMode } from "./pictures";
import { themedImage } from "@/formula";

const LIGHT = "/static/images/drinks/1_light.jpg";
const DARK = "/static/images/drinks/1_dark.jpg";

describe("sharedPicture", () => {
  it("is one picture, or none yet", () => {
    expect(sharedPicture(LIGHT, "")).toBe(true);
    expect(sharedPicture("", DARK)).toBe(true);
    expect(sharedPicture("", "")).toBe(true);
  });

  it("is not two", () => {
    expect(sharedPicture(LIGHT, DARK)).toBe(false);
  });

  it("agrees with what the screens already do", () => {
    // The claim the toggle makes is only true because of this: one picture in
    // one slot is drawn in both themes, with no second slot involved.
    for (const [light, dark] of [
      [LIGHT, ""],
      ["", DARK],
    ]) {
      expect(sharedPicture(light, dark)).toBe(true);
      expect(themedImage(light, dark, "light")).toBe(light || dark);
      expect(themedImage(light, dark, "dark")).toBe(dark || light);
    }
  });
});

describe("soleMode", () => {
  it("is the slot the picture is actually in", () => {
    expect(soleMode(LIGHT, "")).toBe("light");
    expect(soleMode("", DARK)).toBe("dark");
  });

  it("is light when there is nothing yet", () => {
    expect(soleMode("", "")).toBe("light");
  });

  it("is light when there are two, which is not its case", () => {
    // The one box is only drawn for one picture; this is the answer it would
    // give if it were, and it should not be the dark one.
    expect(soleMode(LIGHT, DARK)).toBe("light");
  });
});
