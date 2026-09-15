import { useEffect, useRef } from "react";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { ACTIVITY_EVENTS, pollInterval, shouldForget } from "@/lib/idle";

/**
 * Log a guest out once they stop using the machine.
 *
 * A glass is how somebody says who they are, which makes tapping one both a
 * question ("whose is this?") and a claim ("these drinks are mine"). Somebody
 * who only wanted the question walks away still logged in, and the next person
 * at the machine pours on their tab.
 *
 * Only guests. Staff and admins typed a password to get in, and throwing them
 * out of a half-finished recipe because they were reading something is a
 * worse bug than the one this fixes.
 *
 * Mounted once, at the layout, rather than per page: the timer has to survive
 * moving between screens, and a guest browsing the menu is exactly the person
 * it is counting.
 */
export function useGuestIdle() {
  const { session, logout } = useAuth();
  const { options: display } = useDisplayOptions();
  const limit = Number(display.guest_idle_seconds ?? 0);
  const isGuest = session.authenticated && session.role === "guest";
  // Not seeded during render: reading the clock there is impure, and the
  // effect below sets it the moment it matters anyway.
  const lastSeen = useRef(0);

  useEffect(() => {
    if (!isGuest || limit <= 0) return;

    lastSeen.current = Date.now();
    const touched = () => {
      lastSeen.current = Date.now();
    };
    // Capture phase, because scrolling happens inside elements and a listener
    // on window would otherwise never hear it.
    for (const event of ACTIVITY_EVENTS) {
      window.addEventListener(event, touched, { capture: true, passive: true });
    }

    const timer = window.setInterval(() => {
      if (shouldForget(Date.now() - lastSeen.current, limit)) {
        // Really ends the session rather than only hiding it: the point is
        // that the next person cannot pour as them, and the server is what
        // decides that.
        void logout();
      }
    }, pollInterval(limit));

    return () => {
      window.clearInterval(timer);
      for (const event of ACTIVITY_EVENTS) {
        window.removeEventListener(event, touched, { capture: true });
      }
    };
  }, [isGuest, limit, logout]);
}
