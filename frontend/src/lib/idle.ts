/**
 * Forgetting a guest who walked away.
 *
 * Somebody taps a glass to find out whose it is, reads the answer and puts it
 * down. Without this the machine goes on believing they are standing there,
 * and the next person to walk up pours a drink onto their tab.
 *
 * The decision of *when* is pulled out of the hook so it can be tested without
 * timers or a DOM: given how long ago they last did something and how long the
 * bar allows, should they be forgotten?
 */

/** What counts as still being there. Scrolling the menu is the common one. */
export const ACTIVITY_EVENTS = [
  "pointerdown",
  "keydown",
  "scroll",
  "wheel",
  "touchstart",
  "touchmove",
] as const;

/**
 * Whether somebody idle this long should be logged out.
 *
 * `limitSeconds` of 0 or less means never, which is how a bar turns this off.
 * Staff and admins are not passed to this at all: they typed a password to get
 * in, and being thrown out of a half-finished recipe is its own bug.
 */
export function shouldForget(idleMs: number, limitSeconds: number): boolean {
  if (!Number.isFinite(limitSeconds) || limitSeconds <= 0) return false;
  return idleMs >= limitSeconds * 1000;
}

/**
 * How long to wait before asking again.
 *
 * Polling rather than one timer armed for the full period, because the clock
 * that matters is "since they last did something" and that moves. A tenth of
 * the limit keeps the check cheap and the overshoot small, with a floor so a
 * very short limit does not spin.
 */
export function pollInterval(limitSeconds: number): number {
  return Math.max(1000, Math.floor((limitSeconds * 1000) / 10));
}
