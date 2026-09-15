import { describe, it, expect } from "vitest";
import { hueFor, initialFor, HUES } from "./avatar";

describe("the letter shown when there is no photo", () => {
  it("is the first letter, capitalised", () => {
    expect(initialFor("sam")).toBe("S");
    expect(initialFor("Robin")).toBe("R");
  });

  it("ignores leading space rather than showing a blank circle", () => {
    expect(initialFor("  ada")).toBe("A");
  });

  it("does not cut an emoji in half", () => {
    // [0] would take one surrogate of the pair and render a replacement box.
    expect(initialFor("🍸 Bar")).toBe("🍸");
    expect(Array.from(initialFor("🍸 Bar"))).toHaveLength(1);
  });

  it("handles a name that is only an astral character", () => {
    expect(initialFor("𝒮am")).toBe("𝒮".toUpperCase());
  });

  it("always has something to show", () => {
    expect(initialFor("")).toBe("?");
    expect(initialFor("   ")).toBe("?");
  });
});

describe("the colour behind it", () => {
  it("is the same for the same person every time", () => {
    expect(hueFor("Sam")).toBe(hueFor("Sam"));
  });

  it("is always a hue we chose", () => {
    for (const name of ["Sam", "Robin", "Ada", "", "🍸", "a very long name indeed"]) {
      expect(HUES).toContain(hueFor(name));
    }
  });

  it("spreads a bar full of people across the palette", () => {
    const names = ["Sam", "Robin", "Ada", "Karl", "Jo", "Alex", "Mo", "Kit", "Ed"];
    const used = new Set(names.map(hueFor));
    expect(used.size).toBeGreaterThan(3);
  });

  it("does not throw on a name it has never seen", () => {
    expect(() => hueFor("")).not.toThrow();
  });
});
