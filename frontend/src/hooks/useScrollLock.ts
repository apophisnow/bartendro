import { useEffect } from "react";

/**
 * Stop the page behind an overlay from scrolling.
 *
 * Without it the menu slides about under the welcome screen: the overlay is
 * `fixed`, so a finger dragged across it reaches the document behind and moves
 * a page nobody can see properly. On a tablet at a bar that reads as the
 * machine being broken.
 *
 * Counted rather than a plain flag. Two overlays can be up at once -- a tap
 * arriving while the lucky modal is open does exactly that -- and whichever
 * unmounted first would otherwise hand scrolling back while the other is still
 * covering the screen.
 *
 * `ModalShell` is the only caller, and calling it from anywhere else is worth a
 * second thought: an overlay that locks the page is also an overlay that has to
 * scroll its own contents, and that is the shell's other half.
 */
let locks = 0;
let restore = "";

export function useScrollLock(locked: boolean) {
  useEffect(() => {
    if (!locked) return;

    if (locks === 0) {
      restore = document.body.style.overflow;
      document.body.style.overflow = "hidden";
    }
    locks += 1;

    return () => {
      locks -= 1;
      if (locks === 0) document.body.style.overflow = restore;
    };
  }, [locked]);
}
