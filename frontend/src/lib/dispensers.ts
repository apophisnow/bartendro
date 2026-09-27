/**
 * A row of the dispensers page, edited before the machine has answered.
 *
 * Two functions of three lines each, and they live here rather than inline
 * for one reason: a literal written inside `setDispensers(prev =>
 * prev.map(...))` is **not** checked against `DispenserInfo`. Excess-property
 * checking wants a fresh object literal in a contextually typed position, and
 * a literal returned from a `.map` callback is neither -- so
 * `{ ...d, container: v }` compiles happily, sets a key nothing reads, and
 * leaves the row exactly as it was.
 *
 * Which is what happened when `container` became `vessel`. Four optimistic
 * writes went on spelling it the old way, through `tsc -b`, eslint and 424
 * tests, and the only symptom was that the page felt slow again: the refetch
 * does still arrive and does still put the right answer on the screen, so
 * nothing is ever wrong, it is only late. That is a bug you cannot see on a
 * fast machine and cannot fail a test on at all.
 *
 * What fixes it is not moving the code here, which on its own changes
 * nothing -- a spread over `...row` is still unchecked in a `.map` whatever
 * file it sits in. It is that each edit is written out as a declared
 * `Partial<Row>` first, which is a contextually typed literal, which is the
 * position where TypeScript does look at the keys. `container:` is a
 * compile error in this file. It was not one anywhere else.
 */
import type { Vessel } from "@/types";

/** The one level that is not a reason to go and fetch a bottle. */
export const LEVEL_OK = 1;

/**
 * What these touch, which is less than a row and much less than a bottle.
 *
 * Named structurally rather than as `DispenserInfo` and `Vessel` so that the
 * signature says which five fields move -- and so a test can put a bottle on
 * a pump without first inventing twenty-five fields' worth of one. Same
 * reasoning as `percentFull` in `lib/vessels.ts`, which asks for the three
 * numbers it divides.
 */
type Held = Pick<Vessel, "ingredient_id" | "ingredient_name" | "dispenser_id">;
type Row<V> = {
  id: number;
  vessel: V | null;
  ingredient_id: number;
  ingredient_name: string;
  level_state: number;
};

/**
 * A vessel standing on a pump, on screen, now.
 *
 * The ingredient is copied out of the vessel rather than passed in beside it,
 * because a pump holds whatever the bottle holds. That is the rule the whole
 * page rests on, and a caller allowed to say otherwise is a caller that can
 * label a jug of vodka water.
 *
 * `level_state` is deliberately left alone. It is the machine's answer,
 * worked out from whether this bar has sensors and where its warnings sit,
 * and this page is not told enough to guess it -- so the status word is the
 * one thing on the row that waits for the read-back.
 */
export function standing<V extends Held, T extends Row<V>>(
  rows: T[],
  pumpId: number,
  vessel: V
): T[] {
  // The patch is written out as its own `Partial<Row>` rather than spread
  // straight into the row, and that is the entire point of this file. A
  // literal assigned to a declared type is checked for keys it should not
  // have; the same literal spread over `...row` inside a `.map` is not, and
  // `container:` sailed through four times. Do not inline it.
  const onIt: Partial<Row<V>> = {
    vessel: { ...vessel, dispenser_id: pumpId },
    ingredient_id: vessel.ingredient_id,
    ingredient_name: vessel.ingredient_name,
  };
  return rows.map((row) => (row.id === pumpId ? { ...row, ...onIt } : row));
}

/**
 * Nothing on the pump, on screen, now.
 *
 * `LEVEL_OK` here and not in `standing`, because a pump with nothing on it is
 * the one level nothing can be wrong about -- it is what the machine answers
 * for a bare pump, so it is not a guess.
 */
export function bare<T extends Row<unknown>>(rows: T[], pumpId: number): T[] {
  const empty: Partial<Row<unknown>> = {
    vessel: null,
    ingredient_id: 0,
    ingredient_name: "",
    level_state: LEVEL_OK,
  };
  return rows.map((row) => (row.id === pumpId ? { ...row, ...empty } : row));
}

/**
 * Both at once: picked up from one pump and put down on another.
 *
 * Either end may be missing, and that is a real move rather than a guard: a
 * bottle dragged off a pump onto the shelf has no `to`, and one dragged off
 * the shelf onto a pump has no `from`.
 */
export function moved<V extends Held, T extends Row<V>>(
  rows: T[],
  from: number | null,
  to: number | null,
  vessel: V
): T[] {
  const off = from ? bare(rows, from) : rows;
  return to ? standing(off, to, vessel) : off;
}

/**
 * A pump's own id as the driver's startup log prints it (`%02X`), so what the
 * page says can be found in the log without converting anything.
 */
export function pumpIdLabel(id: number): string {
  return id.toString(16).toUpperCase().padStart(2, "0");
}
