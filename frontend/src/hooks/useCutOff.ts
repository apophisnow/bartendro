import { useCallback } from "react";
import { toast } from "sonner";
import { fetchDrinks, fetchMyBac, pourDrink } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useSound } from "@/hooks/useSound";
import { afterRefusal, type WaterMode } from "@/lib/bac";
import { glassOf, pourOf, readInstead } from "@/lib/cutoff";
import type { BacEstimate } from "@/types";

/** What a screen should show, once a refused pour has been looked into. */
export interface CutOff {
  estimate: BacEstimate;
  /**
   * What was poured in its place, by name, or "" when nothing was.
   *
   * Named because the bar chooses it: a card promising water over a glass of
   * ginger ale describes something that did not happen.
   */
  instead: string;
}

/**
 * Work out whether a refused pour was the bar's own limit, and act on it.
 *
 * Three answers, because there are three: the notice to show, "handled" for a
 * glass of something poured without comment, and null for a refusal that was
 * about something else entirely and whose message the caller should report.
 *
 * Asked rather than parsed out of the message: the server decides where the
 * limit is, and the question is only put when a pour has already failed, so it
 * costs nothing in the ordinary case. Most refusals are an empty bottle or a
 * full glass and come back null.
 *
 * The sound belongs here too, so two screens cannot disagree about when it
 * plays.
 */
export function useCutOff() {
  const { session } = useAuth();
  const { options: display } = useDisplayOptions();
  const cutOffSound = useSound(String(display.sound_bac_cutoff ?? ""));
  const cutoff = Number(display.bac_cutoff ?? 0);
  const mode = String(display.cutoff_pour ?? "no") as WaterMode;
  const chosen = String(display.cutoff_pour_choice ?? "");
  const drinkSize = Number(display.drink_size ?? 0);
  const capacity = session.glass_capacity_ml;
  const authenticated = session.authenticated;

  /**
   * Pour whatever the bar named instead, and say what it was.
   *
   * Through the ordinary pour endpoint, which is the whole trick: a cutoff
   * lets through anything with no alcohol in it, so the water or the Shirley
   * Temple simply pours. That is also the rail under the setting -- pointed at
   * something alcoholic it is refused exactly as the drink it was standing in
   * for, and the guest gets the plain notice after all.
   *
   * A bottle fills the glass in front of them; a recipe is made at its own
   * size, like any other drink.
   */
  const pourInstead = useCallback(async (): Promise<string> => {
    const choice = readInstead(chosen);
    if (!choice) return "";
    try {
      const drinks = await fetchDrinks();

      if (choice.kind === "drink") {
        const drink = drinks.find((d) => d.id === choice.id);
        const pours = drink ? pourOf(drink) : [];
        if (!drink || pours.length === 0) return "";
        await pourDrink(drink.id, pours);
        return drink.name;
      }

      // The menu is where a name for a bottle can be had without an
      // administrator's endpoint, and a screen a guest is standing at is not
      // logged into one.
      const named = drinks
        .flatMap((d) => d.ingredients)
        .find((line) => line.ingredient_id === choice.id);
      // Drink 0 is a pour with no recipe behind it.
      await pourDrink(0, [{ ingredient_id: choice.id, ml: glassOf(capacity, drinkSize) }]);
      return named?.name ?? "";
    } catch {
      return "";
    }
  }, [chosen, capacity, drinkSize]);

  return useCallback(async (): Promise<CutOff | "handled" | null> => {
    if (cutoff <= 0 || !authenticated) return null;
    let estimate: BacEstimate;
    try {
      estimate = await fetchMyBac();
    } catch {
      return null;
    }
    if (estimate.bac < cutoff) return null;

    // Attempted before deciding what to say, because whether it worked is part
    // of the decision: asked for quietly, with nothing named or nothing
    // loaded, the answer has to be the notice after all.
    const instead = mode === "no" ? "" : await pourInstead();

    if (afterRefusal(estimate.bac, cutoff, mode, Boolean(instead)) === "quiet") {
      // What poured, and no claim about what was asked for. A machine that
      // says "Cosmopolitan poured" over a glass of water is lying to somebody
      // in no state to check.
      toast.success(`${instead} poured`);
      return "handled";
    }

    cutOffSound();
    return { estimate, instead };
  }, [cutoff, mode, authenticated, cutOffSound, pourInstead]);
}
