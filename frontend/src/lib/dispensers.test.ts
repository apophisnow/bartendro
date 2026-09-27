import { describe, it, expect } from "vitest";
import { LEVEL_OK, bare, moved, pumpIdLabel, standing } from "./dispensers";

const jug = { id: 7, ingredient_id: 3, ingredient_name: "Vodka", dispenser_id: 0 };
const pump = (id: number, over: object = {}) => ({
  id,
  vessel: null as typeof jug | null,
  ingredient_id: 0,
  ingredient_name: "",
  level_state: 0,
  ...over,
});

describe("standing", () => {
  it("puts the bottle on the row, not beside it", () => {
    // The regression this file exists for: the key was `container`, the row
    // reads `vessel`, and nothing on either side complained. Assert the
    // field by name, because the field by name is what broke.
    const [row] = standing([pump(1)], 1, jug);
    expect(row.vessel).not.toBeNull();
    expect(row.vessel!.id).toBe(7);
  });

  it("takes the ingredient from the bottle", () => {
    // A pump holds whatever the bottle holds, and there is no second copy to
    // disagree -- which is the whole of `loaded_with` expressed on screen.
    const [row] = standing([pump(1)], 1, jug);
    expect(row.ingredient_id).toBe(3);
    expect(row.ingredient_name).toBe("Vodka");
  });

  it("tells the bottle where it is standing", () => {
    // The shelf and the pumps are told apart by this number, so a jug that
    // arrives still carrying 0 is drawn in both places at once.
    const [row] = standing([pump(4)], 4, jug);
    expect(row.vessel!.dispenser_id).toBe(4);
  });

  it("leaves the status word to the machine", () => {
    // Worked out from whether this bar has liquid level sensors and where its
    // warnings sit. The page is not told either, so it does not guess: a
    // wrong "OK" over an empty bottle is worse than a late one.
    const [row] = standing([pump(1, { level_state: 2 })], 1, jug);
    expect(row.level_state).toBe(2);
  });

  it("leaves every other pump alone", () => {
    const rows = standing([pump(1), pump(2)], 2, jug);
    expect(rows[0].vessel).toBeNull();
    expect(rows[1].vessel).not.toBeNull();
  });

  it("does not write through the row it was given", () => {
    // These run while a request is in the air and the old array is what gets
    // put back if it fails. Mutating it in place makes the rollback a no-op.
    const before = pump(1);
    standing([before], 1, jug);
    expect(before.vessel).toBeNull();
  });
});

describe("bare", () => {
  it("empties the pump", () => {
    const [row] = bare(standing([pump(1)], 1, jug), 1);
    expect(row.vessel).toBeNull();
    expect(row.ingredient_id).toBe(0);
    expect(row.ingredient_name).toBe("");
  });

  it("calls a pump with nothing on it OK", () => {
    // The one reading nothing can be wrong about, and what the machine
    // answers for a bare pump -- so it is not a guess like the one
    // `standing` declines to make.
    const [row] = bare([pump(1, { level_state: 0 })], 1);
    expect(row.level_state).toBe(LEVEL_OK);
  });
});

describe("moved", () => {
  it("picks up from one pump and puts down on another", () => {
    const rows = moved([pump(1, { vessel: jug }), pump(2)], 1, 2, jug);
    expect(rows[0].vessel).toBeNull();
    expect(rows[1].vessel!.dispenser_id).toBe(2);
  });

  it("is a drag to the shelf when there is nowhere to put it", () => {
    const rows = moved([pump(1, { vessel: jug })], 1, null, jug);
    expect(rows[0].vessel).toBeNull();
  });

  it("is a drag off the shelf when it came from nowhere", () => {
    const rows = moved([pump(1)], null, 1, jug);
    expect(rows[0].vessel!.id).toBe(7);
  });
});

describe("pumpIdLabel", () => {
  it("is two hex digits, as the startup log writes it", () => {
    expect(pumpIdLabel(0)).toBe("00");
    expect(pumpIdLabel(10)).toBe("0A");
    expect(pumpIdLabel(0xfe)).toBe("FE");
  });
});
