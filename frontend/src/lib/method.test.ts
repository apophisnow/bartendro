import { describe, it, expect } from "vitest";
import { methodSplit, needsPreparation } from "./method";
import type { Drink, DrinkIngredient, DrinkStep } from "@/types";

const step = (id: number, text: string): DrinkStep => ({ id, seq: id, text });

const line = (id: number, name: string, stepId: number | null) =>
  ({ id, name, step_id: stepId, scaledMl: 15 }) as unknown as DrinkIngredient & {
    scaledMl: number;
  };

const shaken = {
  steps: [
    step(1, "Put a shaker under the spout"),
    step(2, "Fill it with ice"),
    step(3, "Shake hard for ten seconds"),
    step(4, "Strain into your glass"),
  ],
  steps_before_pour: 2,
} as unknown as Pick<Drink, "steps"> & { steps_before_pour: number };

describe("methodSplit", () => {
  it("cuts the list where the machine takes its turn", () => {
    const { before, after } = methodSplit(shaken);

    expect(before.map((s) => s.text)).toEqual(["Put a shaker under the spout", "Fill it with ice"]);
    expect(after.map((s) => s.text)).toEqual([
      "Shake hard for ten seconds",
      "Strain into your glass",
    ]);
  });

  it("puts everything after the pour when nothing comes first", () => {
    // Which is every recipe that existed before this, and most of them after.
    const { before, after } = methodSplit({ ...shaken, steps_before_pour: 0 });

    expect(before).toEqual([]);
    expect(after).toHaveLength(4);
  });

  it("puts everything before it when the pour comes last", () => {
    // "Build in the glass over ice": the setup is the whole method and there
    // is nothing to say once it has poured.
    const { before, after } = methodSplit({ ...shaken, steps_before_pour: 4 });

    expect(before).toHaveLength(4);
    expect(after).toEqual([]);
  });

  it("sends a by-hand line to the side its own step is on", () => {
    // The point of splitting at a step rather than flagging each one: the egg
    // white is asked for while the shaker is being filled, not afterwards
    // over a finished drink.
    const { beforeByHand, afterByHand } = methodSplit(shaken, [
      line(1, "Egg white", 2),
      line(2, "Mint", 4),
    ]);

    expect(beforeByHand.map((l) => l.name)).toEqual(["Egg white"]);
    expect(afterByHand.map((l) => l.name)).toEqual(["Mint"]);
  });

  it("sends a line attached to no step after the pour", () => {
    // Where every line went before any of this existed.
    const { beforeByHand, afterByHand } = methodSplit(shaken, [line(1, "Lime wedge", null)]);

    expect(beforeByHand).toEqual([]);
    expect(afterByHand.map((l) => l.name)).toEqual(["Lime wedge"]);
  });

  it("holds the cut inside the list it is cutting", () => {
    // Two fields in one payload: a count that outran its steps should split
    // the list oddly rather than index off the end of it.
    expect(methodSplit({ ...shaken, steps_before_pour: 99 }).after).toEqual([]);
    expect(methodSplit({ ...shaken, steps_before_pour: -3 }).before).toEqual([]);
  });

  it("loses nothing and says nothing twice", () => {
    // The failure that would be quietest: a line falling between the two
    // sides is an instruction nobody is ever given, on a screen whose whole
    // job is to give them. And one landing on both is the same instruction
    // before and after the drink.
    const lines = [
      line(1, "Egg white", 2),
      line(2, "Mint", 4),
      line(3, "Lime wedge", null),
      line(4, "Ice", 1),
    ];

    for (const at of [0, 1, 2, 3, 4]) {
      const { beforeByHand, afterByHand } = methodSplit(
        { ...shaken, steps_before_pour: at },
        lines
      );
      const names = [...beforeByHand, ...afterByHand].map((l) => l.name).sort();

      expect(names).toEqual(["Egg white", "Ice", "Lime wedge", "Mint"]);
    }
  });

  it("says nothing about a recipe with no method at all", () => {
    const { before, after } = methodSplit({ steps: [], steps_before_pour: 2 } as never);

    expect(before).toEqual([]);
    expect(after).toEqual([]);
  });
});

describe("needsPreparation", () => {
  it("is whether anybody has to do something first", () => {
    expect(needsPreparation({ steps_before_pour: 2 })).toBe(true);
    expect(needsPreparation({ steps_before_pour: 0 })).toBe(false);
  });

  it("is false for a drink that has never been asked", () => {
    // An older machine's payload, or a literal in a test that predates the
    // field. Not a drink that needs setting up.
    expect(needsPreparation({})).toBe(false);
  });
});
