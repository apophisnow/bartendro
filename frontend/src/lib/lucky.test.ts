import { describe, it, expect } from "vitest";
import { pickLucky } from "./lucky";

const drinks = [{ id: 1 }, { id: 2 }, { id: 3 }];

describe("picking a drink at random", () => {
  it("always hands back a drink", () => {
    // The button that sometimes clears the screen is the bug this replaces.
    for (let i = 0; i < 200; i++) {
      expect(pickLucky(drinks, drinks[i % 3])).not.toBeNull();
    }
  });

  it("never hands back the one already showing", () => {
    for (const current of drinks) {
      for (let i = 0; i < 50; i++) {
        expect(pickLucky(drinks, current)?.id).not.toBe(current.id);
      }
    }
  });

  it("repeats the only drink there is rather than giving up", () => {
    const one = [{ id: 7 }];
    expect(pickLucky(one, one[0])?.id).toBe(7);
  });

  it("has nothing to offer when nothing can be poured", () => {
    expect(pickLucky([], null)).toBeNull();
  });

  it("reaches every drink", () => {
    const seen = new Set<number>();
    for (let i = 0; i < 300; i++) seen.add(pickLucky(drinks, null)!.id);
    expect([...seen].sort()).toEqual([1, 2, 3]);
  });

  it("survives a random that returns its upper bound", () => {
    // Math.random() is exclusive of 1, but a stub or a rounding quirk should
    // not index past the end of the list.
    expect(pickLucky(drinks, null, () => 1)).not.toBeUndefined();
  });
});

import { pickLuckyOutcome } from "./lucky";

const OFF = { enabled: false, chance: 0, ingredientId: 0 };
const LOADED = { enabled: true, chance: 100, ingredientId: 42 };

describe("what feeling lucky turns out to mean", () => {
  it("is an ordinary drink when the bar has not asked for anything else", () => {
    const out = pickLuckyOutcome(drinks, null, OFF);
    expect(out?.kind).toBe("drink");
    expect(out?.drink).not.toBeNull();
  });

  it("is a shot when it is switched on, loaded, and the dice agree", () => {
    const out = pickLuckyOutcome(drinks, null, LOADED, () => 0);
    expect(out).toEqual({ kind: "tequila", drink: null, ingredientId: 42 });
  });

  it("never fires when no tequila is plumbed in, however lucky the roll", () => {
    // The whole point of asking the machine what is loaded: promising a shot
    // it cannot pour is worse than not offering one.
    const out = pickLuckyOutcome(drinks, null, { ...LOADED, ingredientId: 0 }, () => 0);
    expect(out?.kind).toBe("drink");
  });

  it("never fires when the bar has switched it off", () => {
    const out = pickLuckyOutcome(drinks, null, { ...LOADED, enabled: false }, () => 0);
    expect(out?.kind).toBe("drink");
  });

  it("never fires at nought percent", () => {
    const out = pickLuckyOutcome(drinks, null, { ...LOADED, chance: 0 }, () => 0);
    expect(out?.kind).toBe("drink");
  });

  it("respects the odds the bar set", () => {
    const at = (roll: number) =>
      pickLuckyOutcome(drinks, null, { ...LOADED, chance: 10 }, () => roll)?.kind;
    expect(at(0.05)).toBe("tequila"); // 5% -- inside 10
    expect(at(0.099)).toBe("tequila");
    expect(at(0.1)).toBe("drink"); // exactly 10% -- outside
    expect(at(0.5)).toBe("drink");
  });

  it("can still hand out a shot when nothing on the menu is pourable", () => {
    // A machine loaded with one bottle of tequila has no drinks and one shot.
    const out = pickLuckyOutcome([], null, LOADED, () => 0);
    expect(out?.kind).toBe("tequila");
  });

  it("has nothing to offer when there is nothing at all", () => {
    expect(pickLuckyOutcome([], null, OFF)).toBeNull();
  });
});
