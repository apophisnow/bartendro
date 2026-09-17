/**
 * When the machine asks who is pouring.
 *
 * Kept out of the overlay so the rules can be read and tested without a DOM.
 */

/** How a machine asks who is pouring. */
export type Asking =
  /** Nothing pours without a name and there is not one. Up, and it stays up. */
  | "now"
  /** Anybody may pour, so the question is an invitation and not a gate. */
  | "when-idle"
  /** Somebody is logged in. Nothing to ask. */
  | "never";

/**
 * How this machine should be asking, if at all.
 *
 * The two bars want opposite things from the same modal. One will not pour
 * for a stranger, so the question is the first thing on the screen and being
 * without an answer is the problem. The other pours for anybody, so the same
 * modal in front of the menu is just something in the way -- there it waits
 * for the machine to be left alone, which is its only clue that the person it
 * was talking to has gone and somebody new is standing there.
 *
 * `tappable` is whether a tap can happen at this screen at all, and it settles
 * the question before either of those gets to: the modal is a picture of a tag
 * and an instruction to hold one against a reader. Where there is no reader
 * within reach there is nothing to hold it against, and a machine that will
 * not pour without a name would otherwise show that instruction over the menu
 * all evening with no way to obey it. Two things make it false -- the bar
 * reads no tags, and this is not the screen the reader is next to. See
 * `tapsHappenHere`.
 */
export function asking(mustLogin: boolean, authenticated: boolean, tappable: boolean): Asking {
  if (!tappable || authenticated) return "never";
  return mustLogin ? "now" : "when-idle";
}

/**
 * Whether the reader is within reach of this screen.
 *
 * The reader is a USB device plugged into the machine, so the question it asks
 * belongs to the screen standing beside it. Once the bar has said which screen
 * that is -- by pairing one as a control -- every other browser is somebody's
 * phone reading the menu from across the room, and asking them to hold a glass
 * against a reader they cannot reach is noise over a menu they only wanted to
 * read.
 *
 * A bar that has paired no control screen gets the question everywhere,
 * because nothing has told the machine which screen is its own, and the tablet
 * at the bar is still the tablet at the bar whether or not anybody paired it.
 * Deliberately not tied to whether pairing is *enforced*: somebody who paired
 * the bar tablet and left the switch off has still said which screen it is.
 */
export function tapsHappenHere(device: string, controlPaired: boolean): boolean {
  if (!controlPaired) return true;
  return device === "control";
}

/**
 * Whether the overlay belongs on screen.
 *
 * `open` is a tap being answered, and it wins outright: somebody holding a
 * glass against the reader has asked a question and is owed the answer,
 * whatever the bar's settings say.
 *
 * Otherwise it is up whenever the machine needs somebody logged in and nobody
 * has waved the question away.
 */
export function shouldShow(open: boolean, required: boolean, waved: boolean): boolean {
  return open || (required && !waved);
}

/**
 * Whether a wave-away should be forgotten.
 *
 * Waving the question away is one person saying "not me, I am only reading".
 * It stops meaning anything once the machine changes hands, and `required`
 * turning back on is what that looks like from in here: somebody logged out,
 * by hand or by the idle clock, or the bar turned "log in to pour" on while
 * nobody was.
 *
 * On the change and not on the state, so a machine that has required a login
 * all evening does not wipe the form somebody is halfway through filling in.
 */
export function shouldAskAgain(wasRequired: boolean, required: boolean): boolean {
  return required && !wasRequired;
}
