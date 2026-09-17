import type { Session } from "@/types";

/**
 * Whether this browser may pour, and why not when it may not.
 *
 * A copy of two rules the server already enforces -- `device_required(control)`
 * and the "log in to dispense" setting -- and it is a copy on purpose. The
 * server refuses whatever the browser believed; this is so a screen that was
 * never going to be allowed does not offer the button and then take it back,
 * which is worse than not offering it. Every refusal here has a matching one
 * in auth.py and view/ws/drink.py, and if these two ever disagree the server
 * is right.
 *
 * The order matches the server's, which checks the screen before the person:
 * a television on the wall is refused whether or not somebody is logged in on
 * it, so that is the sentence worth showing.
 */
export type NoPour =
  /** Pairing is on and nobody has introduced this screen to the bar. */
  | "unpaired"
  /** A display device. A dashboard on a wall has no business pouring. */
  | "display"
  /** The bar will not pour for a stranger, and nobody has said who this is. */
  | "login";

/** Why this browser cannot pour, or null when it can. */
export function whyNotPour(session: Session, mustLogin: boolean): NoPour | null {
  // Staff and admins are past the screen question entirely: a password
  // outranks a cookie, and pairing is only ever about anonymous screens.
  const staff = session.role === "staff" || session.role === "admin";

  if (session.devices_required && !staff) {
    if (!session.device) return "unpaired";
    if (session.device !== "control") return "display";
  }
  if (mustLogin && !session.authenticated) return "login";
  return null;
}

/**
 * The same answer as a sentence, for the one place on screen that says it.
 *
 * `tagsRead` is whether this bar reads tags at all, and it only changes the
 * last one -- but it changes it into either the right advice or the wrong
 * advice. Telling somebody to tap their glass at a machine with no reader is
 * the most annoying kind of wrong: they will try it.
 */
export function pourRefusal(why: NoPour, tagsRead = true): string {
  switch (why) {
    case "unpaired":
      return "This screen has not been paired with the bar, so it can read the menu and nothing else.";
    case "display":
      return "This screen is a display rather than a control, so drinks are poured somewhere else.";
    case "login":
      return tagsRead
        ? "Nothing pours without a name. Tap your glass, or log in."
        : "Nothing pours without a name. Log in to pour.";
  }
}
