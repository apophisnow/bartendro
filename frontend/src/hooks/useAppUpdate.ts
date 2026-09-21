import { useEffect, useRef } from "react";
import { useStatus } from "@/context/StatusContext";
import { isTyping, shouldReload } from "@/lib/appUpdate";

/**
 * Keep this screen on the build the machine is serving.
 *
 * Mounted once, at the top of the app. Every screen already polls `/ws/status`
 * and the machine now says which build of the browser app it would hand out;
 * a screen whose own build is no longer that one reloads itself.
 *
 * It matters most for the screens nobody is standing at. The tablet on the
 * counter and the board on the wall are open for days, and a deploy leaves
 * them running last week's code with nothing to show for it -- which is how a
 * fix that shipped to the bar went on failing in front of somebody for a
 * quarter of an hour, because the page had not been reloaded.
 *
 * `location.reload()` and nothing cleverer. The page is the unit that went
 * stale; every screen refills its state from the machine on mount, so there is
 * nothing to preserve across it but the work somebody is in the middle of --
 * which is what `shouldReload` waits for.
 */
export function useAppUpdate() {
  const { status } = useStatus();
  const build = status?.build ?? "";
  const busy = Boolean(status?.busy);

  // The build this page came from. Written once, on the first status that
  // carries one, and never again -- the baseline is what makes the comparison
  // mean anything, and a baseline that followed the machine would never
  // differ from it.
  const started = useRef("");
  //: What the poll before this one said, so a new build can be required to
  //: hold still for one interval before anybody acts on it.
  const previous = useRef("");

  useEffect(() => {
    if (!build) return;
    if (!started.current) {
      started.current = build;
      previous.current = build;
      return;
    }
    const settled = previous.current === build;
    previous.current = build;

    if (
      shouldReload({
        started: started.current,
        current: build,
        busy,
        typing: isTyping(document.activeElement),
        settled,
      })
    ) {
      // Said in the log rather than on screen. A reload that announces itself
      // and then happens is two things to read where one of them is gone
      // before it can be read -- and on a wall display there is nobody to
      // read it. Somebody looking for why a tablet blinked finds this.
      console.info("The bar is serving a newer build (%s); reloading.", build);
      window.location.reload();
    }
  }, [build, busy]);
}
