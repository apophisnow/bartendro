import { guestChoices } from "@/lib/guestChoices";
import { useCallback } from "react";
import { toast } from "sonner";
import { fetchDrinks, fetchMyBac, pourDrink } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useSound } from "@/hooks/useSound";
import { afterRefusal, type WaterMode } from "@/lib/bac";
import { glassOf, pourOf, readInstead } from "@/lib/cutoff";
import type { BacEstimate } from "@/types";

/**
 * What was poured in place of the drink that was refused.
 *
 * Two facts and not one. Whether anything poured decides whether the guest is
 * told anything at all; the name is only for saying which, and a bar's water
 * is quite likely in no recipe, which is the only place a guest's screen can
 * learn an ingredient's name. Reading "no name" as "nothing poured" sent
 * somebody the notice over a glass that had just been filled.
 */
export interface Instead {
  poured: boolean;
  /** "" when nothing on the menu names it, which is not the same as nothing. */
  name: string;
}

const NOTHING: Instead = { poured: false, name: "" };

/** What a screen should show, once a refused pour has been looked into. */
export interface CutOff {
  estimate: BacEstimate;
  instead: Instead;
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
  const pourInstead = useCallback(async (): Promise<Instead> => {
    const choice = readInstead(chosen);
    if (!choice) return { poured: false, name: "" };
    try {
      const drinks = await fetchDrinks();

      if (choice.kind === "drink") {
        const drink = drinks.find((d) => d.id === choice.id);
        const pours = drink ? pourOf(drink) : [];
        if (!drink || guestChoices(drink).length || pours.length === 0)
          return { poured: false, name: "" };
        await pourDrink(drink.id, pours);
        return { poured: true, name: drink.name };
      }

      // A glass of it, and as a batch.
      //
      // Not because it is one, but because the exemption is the right one: the
      // per-ingredient ceiling is a sanity check on a recipe, so a mistyped
      // one cannot empty a bottle, and a glass of water is not a recipe. The
      // machine chose this volume itself, from the glass, and 120 ml of a
      // 237 ml tumbler is not the glass of water anybody meant. The size is
      // already held to `glass_capacity_ml`, which is the server's own
      // ceiling with the headroom already taken off.
      // Fast, too: a glass of water is not being measured by anybody, and the
      // person it is for has just been turned down and is standing there while
      // it creeps out of the pump. The recipe branch above is left alone --
      // that one has proportions, and they are the point of it.
      await pourDrink(0, [{ ingredient_id: choice.id, ml: glassOf(capacity, drinkSize) }], {
        batch: true,
        fast: true,
      });

      // Named off the menu if any recipe happens to use it, which is the only
      // place a guest's screen can learn an ingredient's name -- the list of
      // them is staff-only. Whether it poured is not this question: a bar's
      // water is quite likely in no recipe at all, and reading "no name" as
      // "nothing happened" would send somebody the notice over a glass that
      // had just been filled.
      const named = drinks
        .flatMap((d) => d.ingredients)
        .find((line) => line.ingredient_id === choice.id);
      return { poured: true, name: named?.name ?? "" };
    } catch {
      return { poured: false, name: "" };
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
    const instead = mode === "no" ? NOTHING : await pourInstead();

    if (afterRefusal(estimate.bac, cutoff, mode, instead.poured) === "quiet") {
      // What poured, and no claim about what was asked for. A machine that
      // says "Cosmopolitan poured" over a glass of water is lying to somebody
      // in no state to check.
      toast.success(instead.name ? `${instead.name} poured` : "Poured");
      return "handled";
    }

    cutOffSound();
    return { estimate, instead };
  }, [cutoff, mode, authenticated, cutOffSound, pourInstead]);
}
