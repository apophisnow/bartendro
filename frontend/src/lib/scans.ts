/**
 * Which taps a screen acts on.
 *
 * Every scan says where it came from. `reader` is the reader plugged into the
 * machine, which guests tap to say who they are. `staff` is a phone -- one
 * paired as a scanner, or the one in a bartender's hand -- entering glasses or
 * setting up a band. The server already keeps staff scans away from anybody
 * who is not staff; this is the rest of the rule, for the screens that are.
 */

export type ScanSource = "reader" | "staff";

/** The welcome on the counter, or a page staff are working. */
export type Audience = "guest" | "staff";

/**
 * Whether a screen acts on a tap.
 *
 * A guest screen only ever answers the reader: a glass being entered in the
 * back is not somebody arriving. A staff page answers staff scans always, and
 * the reader unless told not to -- a bar whose only reader is the one on the
 * machine has to be able to enter its glasses with it, and a bar that has a
 * scanner phone may not want every guest tapping in at the counter to land on
 * the glassware page instead.
 */
export function hears(audience: Audience, source: ScanSource, listenToReader: boolean): boolean {
  if (audience === "guest") return source === "reader";
  return source === "staff" || listenToReader;
}

/**
 * The source a stream frame names.
 *
 * Missing means a server from before scans said where they came from, when
 * every one was the reader's in effect -- so that is what it is taken for.
 */
export function sourceOf(frame: { source?: string }): ScanSource {
  return frame.source === "staff" ? "staff" : "reader";
}

const KEY = "bartendro.listenToReader";

/**
 * Whether staff pages in this browser answer the machine's reader. On unless
 * somebody turned it off here.
 *
 * Kept by the browser rather than the bar: it is about who is standing where.
 * The tablet at the counter doing glassware between guests wants it on; the
 * phone entering a crate in the back while the bar is busy wants it off.
 */
export function listensToReader(): boolean {
  try {
    return window.localStorage.getItem(KEY) !== "off";
  } catch {
    return true;
  }
}

export function setListensToReader(on: boolean) {
  try {
    window.localStorage.setItem(KEY, on ? "on" : "off");
  } catch {
    // A private window, or storage switched off: the switch still works for
    // as long as the page is open, which is what the caller's state is for.
  }
}
