import type { Drink } from "@/types";
import { isAlcoholic } from "@/formula";

/**
 * The two headings the menu works out from the recipes themselves.
 *
 * Popular is worked out from what has been poured and Other from what nobody
 * filed; these two are worked out from what a drink *is*, which is why they
 * need no history and no membership to store. A recipe qualifies or it does
 * not, and editing it moves it.
 *
 * Both rules live here rather than in the menu because the arranger has to
 * show the operator the same section the guest sees -- two copies of a rule
 * like this disagree the first time either is touched.
 */

/**
 * Nothing alcoholic in it, anywhere.
 *
 * Every line, not every pumped line: a drink finished by hand with a float of
 * rum is not a virgin drink, and the person drinking it does not care which
 * part of it the machine poured.
 *
 * A recipe with no lines at all is not a virgin drink; it is an unfinished
 * recipe, and "every one of no ingredients" would otherwise let it in.
 *
 * `allowBitters` is the bar's, and it is on by default because it is what a
 * bar means by the word: two dashes of Angostura is under a millilitre of
 * 45%, and nobody has ever got drunk on virgin drinks. Turned off, the
 * heading means what somebody avoiding alcohol for religious reasons needs it
 * to mean -- they are not asking about the dose, and Virgin is the one
 * heading they should not have to ask about at all.
 *
 * What counts as a bitters is the kind on the bottle rather than anything
 * worked out from the amount: the shelf's answer, given by the person who
 * stocked it. A bottle filed as bitters and poured by the tumblerful is a
 * mis-entered recipe, not a case to guard against here.
 */
export function isVirgin(drink: Drink, allowBitters = true): boolean {
  if (drink.ingredients.length === 0) return false;
  return !drink.ingredients.some(
    (line) => isAlcoholic(line) && !(allowBitters && line.type === "bitters")
  );
}

/**
 * Somebody has to do something to it.
 *
 * A written step in the method, and nothing else counts. A recipe carrying
 * only a garnish is excluded deliberately: the menu offers "add the cherry"
 * on its own for any drink that has one, so a section built on that would be
 * a section about garnishes rather than about craft -- and it would hold most
 * of the menu.
 *
 * Which step, and whether it comes before or after the machine's turn, does
 * not matter here. Shaken, muddled, stirred, strained or merely garnished on
 * purpose, it is a drink somebody makes rather than presses a button for.
 */
export function isHandCrafted(drink: Drink): boolean {
  return drink.steps.length > 0;
}
