import { useCallback } from "react";
import { toast } from "sonner";
import { fetchMyBac } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { band, warningFor } from "@/lib/bac";

/**
 * Tell somebody where the estimate has got to, when the bar asked for that.
 *
 * Called after a pour rather than before it. The drink is in the glass and
 * this is a figure, not a gate -- a question put first would be a refusal with
 * extra steps, and refusing is the cutoff's job.
 *
 * The estimate is fetched here rather than sent back with the pour because a
 * drink and a shot answer in two different shapes, and one rule for both beats
 * a field on each. It costs a request, and only on a machine where a level has
 * been set: nothing is asked at all otherwise.
 *
 * Silent when it cannot work out an answer. A warning that failed to arrive is
 * not worth a red box over a drink that poured perfectly well.
 */
export function useBacWarning() {
  const { session } = useAuth();
  const { options: display } = useDisplayOptions();
  const warn = Number(display.bac_warn ?? 0);
  const cutoff = Number(display.bac_cutoff ?? 0);
  const authenticated = session.authenticated;

  return useCallback(async () => {
    if (warn <= 0 || !authenticated) return;
    try {
      const estimate = await fetchMyBac();
      const said = warningFor(estimate.bac, warn, cutoff);
      // What the stage is said to do to a person, from the published chart --
      // descriptive, and the same words the panel shows. Still not advice.
      if (said) toast.warning(said, { description: band(estimate.bac).effect });
    } catch {
      // Nothing to say, and nothing worth saying about not being able to.
    }
  }, [warn, cutoff, authenticated]);
}
