/**
 * When the machine asks who is pouring.
 *
 * Two decisions, kept out of the overlay so they can be read and tested
 * without a DOM: whether the question belongs on screen, and when waving it
 * away stops counting.
 */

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
