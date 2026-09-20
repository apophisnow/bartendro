/**
 * Dragging a recipe's method about.
 *
 * The method is a list of steps with the machine's own turn somewhere among
 * them, and `steps_before_pour` counts the steps above it. That is a good way
 * to store it and a poor way to drag it: a drag knows where a thing landed,
 * not how many of a different kind of thing ended up above it.
 *
 * So the list becomes rows -- the steps and the pour, one id each -- and comes
 * back as the two facts the recipe stores. Everything here is a pure function
 * over ids, which is the whole reason it is not in the page: it can be tested
 * without a DOM, a drag, or a recipe.
 */

/** The machine's own turn, which is one row and never two. */
export const POUR_ROW = "pour";

/** One step, by where it sits in the draft's list. */
export function stepRow(index: number): string {
  return `step:${index}`;
}

/**
 * The rows of a method, in the order they are drawn.
 *
 * A recipe with no steps is one row: the pour, on its own. That is the whole
 * method -- the machine pours everything and hands it over -- and saying it as
 * the row that will be there when steps are added beats saying it in a
 * sentence that has to be taken away again.
 *
 * It needs no case of its own. The pour goes after however many steps it is
 * told to follow, and when there are none it goes after none.
 */
export function methodRows(stepCount: number, stepsBeforePour: number): string[] {
  const at = Math.max(0, Math.min(stepCount, stepsBeforePour));
  const rows: string[] = [];
  for (let i = 0; i < stepCount; i += 1) {
    if (i === at) rows.push(POUR_ROW);
    rows.push(stepRow(i));
  }
  if (at >= stepCount) rows.push(POUR_ROW);
  return rows;
}

export interface MethodOrder {
  /** Where each step came from, in the order they are now. */
  order: number[];
  /** How many steps ended up above the pour. */
  stepsBeforePour: number;
}

/**
 * Read an arrangement of rows back as the two things a recipe stores.
 *
 * The count falls out of counting: the pour row's own position, less nothing,
 * because every row above it that is not the pour is a step. Dragging a step
 * across the marker and dragging the marker across a step are the same gesture
 * from the list's point of view, and both arrive here as one answer.
 */
export function readMethod(rows: string[]): MethodOrder {
  const order: number[] = [];
  let stepsBeforePour = 0;
  let seen = false;

  for (const row of rows) {
    if (row === POUR_ROW) {
      stepsBeforePour = order.length;
      seen = true;
      continue;
    }
    order.push(Number(row.slice("step:".length)));
  }

  // A list with no pour row in it pours first, which is what a recipe with no
  // method means and what every recipe meant before any of this existed.
  return { order, stepsBeforePour: seen ? stepsBeforePour : 0 };
}

/**
 * Where a step went, for anything that pointed at it by position.
 *
 * Recipe lines name a step by its place in the list, so a method that has been
 * rearranged leaves them pointing at whatever is in that slot now. Returns a
 * lookup from the old position to the new one.
 */
export function movedTo(order: number[]): (was: number | null) => number | null {
  const map = new Map<number, number>();
  order.forEach((from, to) => map.set(from, to));
  return (was) => (was === null || was === undefined ? null : (map.get(was) ?? null));
}
