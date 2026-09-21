/**
 * Noticing that this page is a version behind.
 *
 * A deploy replaces the files and restarts the machine, and every screen in
 * the building goes on running whatever it loaded into memory. Nothing about
 * that looks wrong: the tablet is responsive, the menu is current, the pours
 * work. It is only the code that is old, and the first sign of it is a bug
 * that was fixed hours ago still happening in front of somebody.
 *
 * So the machine says which build it is serving, on the status poll every
 * screen already makes, and a screen that sees a different answer from the one
 * it started with reloads itself.
 *
 * The decision is here rather than in the hook because reloading a page out
 * from under somebody is the kind of thing that has to be right at three in
 * the morning with a queue at the bar, and the cases worth being careful about
 * are worth writing down as tests.
 */

export interface UpdateState {
  /** The build this page was loaded from. "" until the first status arrives. */
  started: string;
  /** The build the machine is serving now. "" when it has no opinion. */
  current: string;
  /** The machine is pouring. */
  busy: boolean;
  /** Somebody is typing into something. */
  typing: boolean;
  /**
   * The same new build has been reported twice running.
   *
   * A deploy is an rsync, and for the moment it is in flight the machine is
   * serving a shell that may name a bundle which has not landed yet. Reloading
   * into that is a blank screen at the bar, which is worse than the stale code
   * this exists to replace -- so a new answer has to hold for one more poll,
   * ten seconds, before it is believed.
   */
  settled: boolean;
}

/**
 * Whether to reload this page now.
 *
 * Four ways of saying no, and each of them is a way this could go wrong:
 *
 * - **The machine has no opinion.** A development server is not serving a
 *   built app, and vite replaces modules in place -- a page that reloaded
 *   itself there would fight the thing that already works.
 * - **This page has not seen a build yet**, so there is nothing to differ
 *   from. The first answer is the baseline, never a reason to reload.
 * - **The machine is pouring.** A drink in progress is the one moment a
 *   screen must not go blank: the pour survives it, but the person watching
 *   cannot tell that, and the modal that would have said "here is your drink"
 *   goes with the page.
 * - **Somebody is typing.** A half-written recipe is somebody's work, and
 *   losing it to an automatic reload is worse than running old code for
 *   another minute. It is only postponed -- the next poll asks again.
 * - **The new build has only been seen once.** A deploy in flight can name a
 *   bundle that has not arrived, and a screen that reloads into that is a
 *   blank tablet at a bar.
 */
export function shouldReload({ started, current, busy, typing, settled }: UpdateState): boolean {
  if (!current || !started) return false;
  if (current === started) return false;
  return settled && !busy && !typing;
}

/** As much of the focused element as this needs, so the rule stays testable
 *  without a DOM -- `document.activeElement` satisfies it. */
export interface Focused {
  tagName: string;
  isContentEditable?: boolean;
}

/**
 * Whether the person is in the middle of writing something.
 *
 * Asked of whatever has focus rather than tracked by each page, because every
 * page that can be typed into would otherwise have to remember to say so --
 * and the one that forgot would be the one that lost somebody's recipe.
 */
export function isTyping(active: Focused | null): boolean {
  if (!active) return false;
  const tag = (active.tagName || "").toLowerCase();
  if (tag === "input" || tag === "textarea" || tag === "select") return true;
  return active.isContentEditable === true;
}
