import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { pourRefusal, whyNotPour } from "@/lib/pouring";
import type { NoPour } from "@/lib/pouring";

/**
 * Whether to offer a pour button on this screen, and why not when not.
 *
 * A button that cannot pour is a promise the screen does not keep, so every
 * refusal takes it away and the reason is said once above the menu instead.
 * The two rules are independent and both are the server's -- a paired control
 * screen with nobody logged in is refused for the second reason alone, which
 * is why toggling the first changes nothing about it.
 *
 * A hook rather than a prop because the answer is about the browser and the
 * bar's settings, and is therefore the same for every card on the page --
 * threading it down through the menu would mean every list that holds a pour
 * button carrying a flag that never varies within it.
 */
export function useMayPour(): { may: boolean; why: NoPour | null; refusal: string } {
  const { session } = useAuth();
  const { options: display } = useDisplayOptions();
  const why = whyNotPour(session, Boolean(display.must_login_to_dispense));
  return {
    may: why === null,
    why,
    // Worded here rather than at each screen, because getting it right needs
    // one more thing than the reason does: whether there is a reader to tap a
    // glass against.
    refusal: why === null ? "" : pourRefusal(why, Boolean(display.nfc_enabled)),
  };
}
