import { describe, it, expect } from "vitest";
import { HARDWARE, SETTINGS, SYSTEM, parentOf } from "./adminRoutes";

describe("the step back up", () => {
  it("goes to the menu a page is listed on, not straight to the hub", () => {
    expect(parentOf("/admin/network")).toBe(SYSTEM);
    expect(parentOf("/admin/maintenance")).toBe(HARDWARE);
  });

  it("goes from a menu to the menu above it", () => {
    expect(parentOf(HARDWARE.to)).toBe(SETTINGS);
    expect(parentOf(SYSTEM.to)).toBe(SETTINGS);
  });

  it("goes to the hub from a page no menu lists", () => {
    expect(parentOf("/admin/scan")).toBe(SETTINGS);
  });

  it("is not offered on the hub, which has the tab", () => {
    expect(parentOf(SETTINGS.to)).toBeNull();
  });

  it("is not offered on the pages worked during a party", () => {
    expect(parentOf("/admin/dispensers")).toBeNull();
  });
});

describe("the menus", () => {
  // A page listed twice would have two parents, and the back bar would say
  // whichever came first.
  it("list every page once", () => {
    const paths = [SETTINGS, HARDWARE, SYSTEM].flatMap((m) =>
      m.groups.flatMap((g) => g.sections.map((s) => s.to))
    );
    expect(new Set(paths).size).toBe(paths.length);
  });
});
