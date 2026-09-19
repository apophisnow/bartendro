import { useEffect, useRef } from "react";
import { useChanges } from "@/context/ChangesContext";

/**
 * How long to wait for the writes to stop before reading anything back.
 *
 * A batch pour is a dozen requests in a row, and a menu refetched a dozen
 * times is a dozen requests back at a machine that is busy pouring. Every
 * further change inside the window replaces the pending refresh rather than
 * adding one, so a burst costs the same as a single write. Short enough that
 * nobody watching a screen can tell it waited.
 */
const COALESCE_MS = 250;

/**
 * Read this screen's data again whenever anything on the machine changes.
 *
 * One line per screen, and the screen decides what re-reading means -- which
 * is why this takes the page's own loader rather than doing any fetching
 * itself. Pass the quiet form of it: a refresh that fails should leave the
 * list already on screen alone, and only a first load has nothing to fall
 * back to.
 *
 * `when` is for a page with an editor open. Refetching a list is harmless;
 * refetching it out from under somebody halfway through typing into a row of
 * it is not. A page that can be in that state passes `false` while it is, and
 * the refresh it missed happens the moment it passes `true` again -- so the
 * operator who closes a dialog is looking at the machine as it is rather than
 * as it was when they opened it.
 *
 * What it does not do is poll. The count arrives on a stream the moment
 * somebody writes, and on the status poll as a fallback; see
 * context/ChangesContext.tsx.
 */
export function useLiveRefresh(reload: () => void, when = true) {
  const { revision } = useChanges();
  // What this screen's data goes with. Starts at whatever the count was when
  // the screen mounted, so a screen that has just fetched everything does not
  // immediately fetch it again.
  const seen = useRef(revision);
  // Held in a ref and deliberately not a dependency below: most callers pass a
  // fresh closure on every render, and a timer that restarted on each one
  // would never fire while anything else on the page was moving.
  const latest = useRef(reload);
  useEffect(() => {
    latest.current = reload;
  }, [reload]);

  useEffect(() => {
    if (revision === seen.current || !when) return;
    const timer = setTimeout(() => {
      seen.current = revision;
      latest.current();
    }, COALESCE_MS);
    return () => clearTimeout(timer);
  }, [revision, when]);
}
