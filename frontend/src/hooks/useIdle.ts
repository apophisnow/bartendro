import { useEffect, useRef } from "react";
import { ACTIVITY_EVENTS, pollInterval, shouldForget } from "@/lib/idle";

/**
 * Call something once the person in front of the machine stops using it.
 *
 * Two screens want this and mean different things by it. A guest logged in by
 * their glass is logged out again, so the next person does not pour on their
 * tab. An anonymous browser that waved the welcome screen away is asked again,
 * because the person who waved it away has gone and somebody else is standing
 * there now.
 *
 * Both are the same question -- is this still the same person? -- so they are
 * the same clock, and the bar sets it once.
 *
 * `enabled` is checked rather than the caller conditionally calling this: a
 * hook cannot be called conditionally, and the timer has to stop when whatever
 * it was watching for stops applying.
 */
export function useIdle(enabled: boolean, limitSeconds: number, onIdle: () => void) {
  const lastSeen = useRef(0);
  // Held in a ref so a caller passing a fresh closure each render does not
  // tear the listeners down and rebuild them on every keystroke. Written in an
  // effect rather than during render, which is not ours to do.
  const fire = useRef(onIdle);
  useEffect(() => {
    fire.current = onIdle;
  }, [onIdle]);

  useEffect(() => {
    if (!enabled || limitSeconds <= 0) return;

    lastSeen.current = Date.now();
    const touched = () => {
      lastSeen.current = Date.now();
    };
    // Capture phase: scrolling happens inside elements, and a listener on
    // window would otherwise never hear the one thing reading a menu consists
    // of.
    for (const event of ACTIVITY_EVENTS) {
      window.addEventListener(event, touched, { capture: true, passive: true });
    }

    const timer = window.setInterval(() => {
      if (shouldForget(Date.now() - lastSeen.current, limitSeconds)) {
        lastSeen.current = Date.now();
        fire.current();
      }
    }, pollInterval(limitSeconds));

    return () => {
      window.clearInterval(timer);
      for (const event of ACTIVITY_EVENTS) {
        window.removeEventListener(event, touched, { capture: true });
      }
    };
  }, [enabled, limitSeconds]);
}
