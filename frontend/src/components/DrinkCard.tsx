import { guestChoices, needsChoice } from "@/lib/guestChoices";
import { useAuth } from "@/context/AuthContext";
import { recordInterest } from "@/api";
import { referenceFor } from "@/lib/collection";
import { useState, useEffect, useMemo, useRef } from "react";
import type { Drink, DrinkIngredient } from "@/types";
import { useTheme } from "@/context/ThemeContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useUnits } from "@/hooks/useUnits";
import {
  planPour,
  sizeLadder,
  strengthLadder,
  measurableAmount,
  garnishStep,
  themedImage,
  STD_DRINK_ML,
} from "@/formula";
import { methodSplit } from "@/lib/method";
import FinishingSteps from "@/components/FinishingSteps";
import { Card, CardTitle, CardDescription, CardContent, CardFooter } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { AlertTriangle, Blend, Hand, CircleSlash } from "lucide-react";
import { useMayPour } from "@/hooks/useMayPour";

interface DrinkCardProps {
  drink: Drink;
  /**
   * `byHand` travels with the pour because only the card knows it: it falls
   * out of the size and strength somebody set here, and the page that finds
   * out whether the pour actually happened has no way to work it out
   * afterwards.
   */
  onPour: (
    drink: Drink,
    pours: { ingredient_id: number; ml: number }[],
    byHand: (DrinkIngredient & { scaledMl: number })[]
  ) => void;
  defaultDelay?: number;
}

export default function DrinkCard({ drink, onPour, defaultDelay = 3 }: DrinkCardProps) {
  const { session } = useAuth();
  const changes = drink.ingredients.filter(
    (i) =>
      i.dispensed &&
      (i.choice?.preferred
        ? (i.poured_as?.ingredient_id ?? i.ingredient_id) !== i.choice.preferred
        : !!i.poured_as)
  );
  const { resolved: theme } = useTheme();
  const { options: display } = useDisplayOptions();
  // Whether this screen may pour at all. Not a disabled button: a screen that
  // was never going to be allowed should not offer one and then take it back,
  // and the card is still worth reading -- a menu is a menu whether or not the
  // television on the wall can pour from it. The page says why, once.
  const { may: mayPour } = useMayPour();
  const units = useUnits();
  const [isExpanded, setIsExpanded] = useState(false);
  // One strength control or the other: a stepped ladder when the operator
  // offers choices, otherwise the plain Double switch. Held as a rung index so
  // the ladder can change shape without stranding the selection.
  const ladder = useMemo(() => strengthLadder(display.strength_steps), [display.strength_steps]);
  const normalRung = ladder.findIndex((r) => r.multiplier === 1);
  const [rung, setRung] = useState(-1);
  const [isDouble, setIsDouble] = useState(false);
  const strengthRung = rung < 0 || rung >= ladder.length ? normalRung : rung;
  const strength = display.show_strength ? ladder[strengthRung].multiplier : isDouble ? 2 : 1;
  const [pourState, setPourState] = useState<{
    phase: "idle" | "countdown" | "pouring";
    delay: number;
  }>({ phase: "idle", delay: defaultDelay });

  // The taster rung is optional: a machine set up for full drinks should not
  // offer a quarter pour just because the ladder defines one.
  const serving = referenceFor(drink)
    ? drink.ingredients.reduce((ml, line) => ml + (line.ml ?? 0), 0) || drink.sugg_size
    : drink.sugg_size;
  const sizes = useMemo(
    () => sizeLadder(serving).filter((s) => display.show_taster || s.label !== "Taster"),
    [serving, display.show_taster]
  );
  // Track the chosen size by name, not by position. Display options arrive
  // after the first render, so the ladder can gain or lose the taster rung
  // underneath us -- a stored index would then select the wrong size, or point
  // past the end and leave selectedSize undefined.
  const [sizeLabel, setSizeLabel] = useState("Standard");
  const sizeIndex = Math.max(
    0,
    sizes.findIndex((s) => s.label === sizeLabel)
  );
  const selectedSize = sizes[sizeIndex] ?? sizes[sizes.length - 1];

  const plan = useMemo(
    () =>
      planPour(drink.ingredients, {
        targetMl: selectedSize.ml,
        strength,
        standardPourMl: display.standard_pour_ml,
      }),
    [drink.ingredients, selectedSize.ml, strength, display.standard_pour_ml]
  );

  // Worked out from the ingredients each time rather than stored with the
  // method, so it can never describe a garnish the recipe no longer has.
  const garnish = useMemo(
    () => garnishStep(drink.ingredients, drink.steps),
    [drink.ingredients, drink.steps]
  );

  /*
   * What the machine will actually do, one badge per bottle it will reach for.
   *
   * A mix is not a bottle unless one is loaded, so when it is being made the
   * badges are its parts rather than its name -- those are the dispensers that
   * will turn. The recipe's own wording for it survives in the line beneath.
   *
   * Merged by the bottle they end on, because one dispenser running once is
   * one thing happening, however many lines of the recipe asked for it.
   */
  const badges = useMemo(() => {
    const out: {
      key: string;
      name: string;
      role: DrinkIngredient["role"];
      also?: string;
      partOf?: string;
      title?: string;
    }[] = [];
    const pouring = new Map<number, number>();

    const byHandAmount = (i: DrinkIngredient) => {
      const hand = plan.byHand.find((b) => b.ingredient_id === i.ingredient_id);
      return hand ? measurableAmount(i, hand.scaledMl, units.metric) : i.amount;
    };

    for (const i of drink.ingredients) {
      if (i.made_from) {
        for (const part of i.made_from) {
          if (pouring.has(part.ingredient_id)) continue;
          pouring.set(part.ingredient_id, out.length);
          out.push({
            key: `part-${part.ingredient_id}`,
            name: part.short_name || part.name,
            role: "machine",
            partOf: i.name,
            title: `Part of the ${i.name} in this drink`,
          });
        }
        continue;
      }

      const bottle = i.poured_as?.ingredient_id ?? i.ingredient_id;
      if (i.role === "machine" && pouring.has(bottle)) continue;
      if (i.role === "machine") pouring.set(bottle, out.length);

      out.push({
        key: `line-${i.ingredient_id}`,
        // Short where a badge has to fit; the line beneath and the tooltip
        // have room for the whole thing.
        name: i.short_name || i.name,
        role: i.role,
        also: i.poured_as?.short_name || i.poured_as?.name,
        title:
          i.role === "missing"
            ? `${i.name} is not loaded`
            : i.poured_as
              ? `Recipe calls for ${i.name}; pouring ${i.poured_as.name}`
              : i.role === "hand"
                ? `Add ${byHandAmount(i)} ${i.name} yourself`
                : undefined,
      });
    }

    return out;
  }, [drink.ingredients, plan.byHand, units.metric]);

  const reference = referenceFor(drink);
  // Show the whole recipe even with a pump disconnected. The actual pour
  // plan still blocks missing ingredients and never receives these preview lines.
  const preview = plan.missing.length
    ? planPour(
        drink.ingredients.map((i) => (i.role === "missing" ? { ...i, role: "hand" as const } : i)),
        { targetMl: selectedSize.ml, strength, standardPourMl: display.standard_pour_ml }
      )
    : plan;
  const standardDrinks = preview.ethanolMl / STD_DRINK_ML;
  const strong = standardDrinks > 2;

  // A recipe the machine cannot contribute anything to is not a pour.
  const nothingToPour = plan.pours.length === 0;
  // The method, either side of the machine's turn.
  const method = useMemo(() => methodSplit(drink, plan.byHand), [drink, plan.byHand]);
  // Whether this one starts with a person doing something -- a shaker under
  // the spout, ice in it -- before the machine can pour at all.
  const toSetUp = method.before.length > 0 || method.beforeByHand.length > 0;
  // Whether this one ends with a person doing something. The garnish counts:
  // it is derived rather than written down, but a wedge of lime still has to
  // be cut and put on the glass by somebody.
  const toFinish = method.afterByHand.length > 0 || method.after.length > 0 || Boolean(garnish);

  useEffect(() => {
    if (pourState.phase !== "countdown") return;
    const interval = setInterval(() => {
      setPourState((prev) =>
        prev.delay <= 1 ? { phase: "pouring", delay: 0 } : { ...prev, delay: prev.delay - 1 }
      );
    }, 500);
    return () => clearInterval(interval);
  }, [pourState.phase]);

  // What to pour, held where changing it cannot start a second pour.
  //
  // These three were in the dependency array of the effect below, and every
  // one of them is a fresh value on each render of the page above: `onPour` is
  // an arrow function declared in HomePage's body, and `plan` and `drink` move
  // with the menu. The menu reloads whenever the change feed says anything --
  // every few seconds in a working bar, and after every pour.
  //
  // So the effect re-ran while it was still running, and each run sent another
  // pour. One press produced a burst of them, the first took the machine's
  // lock and the rest came back "Bartendro is busy" over a drink that was at
  // that moment pouring. The guest is told their drink failed while watching
  // it being made.
  const latest = useRef({ onPour, drink, plan });
  useEffect(() => {
    latest.current = { onPour, drink, plan };
  }, [onPour, drink, plan]);

  useEffect(() => {
    if (pourState.phase !== "pouring") return;
    let cancelled = false;
    (async () => {
      // Read when the pour starts, so a menu that reloads underneath it
      // changes nothing about the drink already on its way.
      const { onPour: pour, drink: pouring, plan: asPlanned } = latest.current;
      await pour(pouring, asPlanned.pours, asPlanned.byHand);
      if (cancelled) return;
      // Straight back to ready. This used to stop on a "Done" the guest had to
      // press, which was how the card said there was still something to do --
      // a word on a button, on the face of a card whose other side held the
      // instructions. The page puts that in front of them now, so stopping
      // here as well would be a second thing to dismiss saying less.
      setPourState({ phase: "idle", delay: defaultDelay });
    })();
    return () => {
      cancelled = true;
    };
  }, [pourState.phase, defaultDelay]);

  const startPour = () => {
    if (!drink.available || nothingToPour) return;
    setPourState({ phase: "countdown", delay: defaultDelay });
  };
  const cancelPour = () => {
    if (pourState.phase === "countdown") {
      setPourState({ phase: "idle", delay: defaultDelay });
    }
  };

  const batchSuffix = "";
  const buttonText = !drink.available
    ? "Unavailable"
    : nothingToPour
      ? "Nothing to pour"
      : pourState.phase === "countdown"
        ? String(pourState.delay)
        : pourState.phase === "pouring"
          ? `Pouring…${batchSuffix}`
          : `Hold to pour${batchSuffix}`;

  const busy = pourState.phase === "countdown" || pourState.phase === "pouring";
  // Kept apart from the fallback, because the two want opposite treatment. A
  // photograph fills the card and is cropped to do it, which is the whole
  // point -- the drink should be the card. The shipped glass is a drawing on
  // nothing, and cropping it to the same shape cuts the rim off a martini
  // glass, so it sits inside the space instead.
  const photo = themedImage(drink.image_light, drink.image_dark, theme);
  const imgSrc = photo || "/images/drinks/default.svg";

  return (
    <Card
      className={`w-40 shrink-0 gap-0 py-0 sm:w-[200px]${drink.available ? "" : " opacity-60"}`}
    >
      <Collapsible
        open={isExpanded}
        onOpenChange={
          busy
            ? undefined
            : (open) => {
                setIsExpanded(open);
                if (
                  open &&
                  !drink.available &&
                  session.role !== "staff" &&
                  session.role !== "admin"
                )
                  recordInterest(drink.id);
              }
        }
      >
        {/* The picture is the card, and the name sits on it rather than under
            it. What was there before was a 200px stamp centred in 350px of
            padding: three quarters of the card was margin, and the thing
            somebody is choosing between was the smallest part of it.

            The band is a translucent pane rather than a gradient, because the
            text over it has to stay readable against a photograph nobody
            vetted -- a dark wash is no help over a dark photo. Blurred, and in
            the card's own colour, so it reads as part of the card in either
            theme instead of as a black bar in one of them.

            The blur is what carries the legibility, which is what lets the
            tint stay light enough to see the picture through: an opaque strip
            takes the bottom of every photograph away, and the bottom of a
            photograph of a drink is usually the glass. Which is also why the
            light tint is behind `supports-[backdrop-filter]`, as the top bar's
            is: with no blur to do the work, 45% of anything is not a
            background, and the name would be sitting on the photograph. */}
        <CollapsibleTrigger
          render={<div />}
          nativeButton={false}
          className="relative block w-full cursor-pointer text-left"
        >
          <img
            src={imgSrc}
            alt={drink.name}
            className={`aspect-square w-full ${photo ? "object-cover" : "object-contain p-4"}`}
          />
          {/* Said on the face of the card, because the card's face is all most
              people ever see of it: the pour button is on the front and the
              method is on the back, so a drink that needs shaking looked
              exactly like one that does not. The modal after the pour is the
              safety net; this is the part that lets somebody choose. */}
          {toFinish && (
            <span
              className="absolute top-2 left-2 flex items-center rounded-full bg-card-solid/75 p-1.5 backdrop-blur-md supports-[backdrop-filter]:bg-card-solid/55"
              title="You finish this one yourself"
            >
              <Hand className="h-3.5 w-3.5" aria-hidden />
              <span className="sr-only">You finish this one yourself</span>
            </span>
          )}
          <div className="absolute inset-x-0 bottom-0 bg-card-solid/75 px-3 py-2 backdrop-blur-md supports-[backdrop-filter]:bg-card-solid/45">
            <CardTitle className="text-lg leading-tight text-balance">{drink.name}</CardTitle>
            {drink.available && changes.length > 0 && (
              <p className="text-xs">
                {guestChoices(drink).length
                  ? "Substitution needs your OK"
                  : "Available with substitution"}
              </p>
            )}
            {!plan.missing.length && (
              <p
                className={
                  drink.available ? "text-xs text-muted-foreground" : "text-xs text-amber-600"
                }
              >
                {drink.pantry_missing?.length
                  ? "Pantry · " + drink.pantry_missing.join(", ")
                  : nothingToPour
                    ? "Made by hand"
                    : toFinish || toSetUp
                      ? "Manual steps"
                      : "Automatic"}
              </p>
            )}
            {plan.missing.length > 0 && (
              <p className="flex items-start gap-1 pt-0.5 text-xs text-destructive">
                <CircleSlash className="mt-0.5 h-3 w-3 shrink-0" />
                {/* Clamped: the band is over the picture, and a card missing
                    four bottles would otherwise grow up over the whole of it. */}
                <span className="line-clamp-2">
                  Bottles · {plan.missing.map((i) => i.name).join(", ")}
                </span>
              </p>
            )}
          </div>
        </CollapsibleTrigger>

        <CollapsibleContent>
          <CardContent className="space-y-3 py-4">
            {changes.map((i, n) => (
              <p key={n} className="text-sm">
                {needsChoice(i) ? "You can choose" : "Using"}{" "}
                {i.made_from?.map((p) => p.name).join(" + ") || i.poured_as?.name || i.name} in
                place of {i.preferred_name || i.name}.
                {i.expected_abv != null && Math.abs(i.abv - i.expected_abv) >= 5 && (
                  <strong className="block text-amber-600">
                    Ingredient strength changes from {i.expected_abv}% to {i.abv}% ABV. Volume
                    unchanged.
                  </strong>
                )}
              </p>
            ))}
            {!!drink.pantry_missing?.length && (
              <p className="text-sm font-medium text-amber-600">
                Restock {drink.pantry_missing.join(", ")}
              </p>
            )}
            <CardDescription>
              {reference && drink.desc?.endsWith("% ABV before ice")
                ? drink.desc.split(" · ")[0]
                : drink.desc}
            </CardDescription>
            {reference && (
              <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
                {reference.aliases.map((alias) => (
                  <span key={alias}>{alias}</span>
                ))}
                {reference.reference ? (
                  <a
                    className="underline"
                    target="_blank"
                    rel="noopener noreferrer"
                    href={reference.reference}
                  >
                    {reference.reference.includes("iba-world.com")
                      ? "IBA reference"
                      : "Recipe reference"}
                  </a>
                ) : (
                  <span>House recipe</span>
                )}
              </div>
            )}

            <div className="flex flex-wrap gap-1">
              {badges.map((b) => (
                <Badge
                  key={b.key}
                  variant={
                    b.role === "machine"
                      ? "secondary"
                      : b.role === "missing"
                        ? "destructive"
                        : "outline"
                  }
                  className={b.role === "missing" ? "line-through" : undefined}
                  title={b.title}
                >
                  {b.role === "hand" && <Hand className="mr-1 h-3 w-3" />}
                  {b.name}
                  {b.also && <span className="ml-1 font-normal opacity-70">({b.also})</span>}
                  {b.partOf && <Blend className="ml-1 h-3 w-3 opacity-70" />}
                </Badge>
              ))}
            </div>

            {/* Named where there is room to name them. Knowing the glass gets
                something other than what the recipe said is no use without
                knowing what -- most of all if you are avoiding one of them. */}
            {drink.ingredients.some((i) => i.made_from) && (
              <p className="text-xs text-muted-foreground">
                {drink.ingredients
                  .filter((i) => i.made_from)
                  .map((i) => `${i.name} made from ${i.made_from!.map((m) => m.name).join(" + ")}`)
                  .join(". ")}
                .
              </p>
            )}

            {plan.missing.length > 0 && (
              <Alert variant="destructive">
                <AlertTriangle className="h-4 w-4" />
                <AlertDescription>
                  <p className="font-medium">
                    Load {plan.missing.length === 1 ? "this" : "these"} to make it:
                  </p>
                  <ul className="mt-1 ml-4 list-disc">
                    {plan.missing.map((i) => (
                      <li key={i.ingredient_id}>
                        {i.name} ·{" "}
                        {units.volume(
                          preview.byHand.find((line) => line.ingredient_id === i.ingredient_id)
                            ?.scaledMl ?? 0
                        )}
                      </li>
                    ))}
                  </ul>
                </AlertDescription>
              </Alert>
            )}

            <div className="space-y-1 pt-2">
              {plan.pours.map((p, index) => (
                <div
                  key={p.ingredient_id + "-" + index}
                  className="flex justify-between gap-2 text-sm text-muted-foreground"
                  title={
                    p.askedFor !== p.name
                      ? `Recipe calls for ${p.askedFor}; pouring ${p.name}`
                      : undefined
                  }
                >
                  <span className="min-w-0 truncate">
                    {p.askedFor}
                    {p.askedFor !== p.name && <span className="opacity-70"> ({p.name})</span>}
                  </span>
                  <span className="shrink-0 tabular-nums">{units.volume(p.ml)}</span>
                </div>
              ))}
              {plan.byHand.map((i) => (
                <div
                  key={i.ingredient_id}
                  className="flex justify-between text-sm text-muted-foreground/70"
                >
                  <span className="flex items-center gap-1">
                    <Hand className="h-3 w-3" />
                    {i.name}
                  </span>
                  <span className="tabular-nums">
                    {measurableAmount(i, i.scaledMl, units.metric)}
                  </span>
                </div>
              ))}
              <div className="flex justify-between pt-1 text-base font-medium">
                <span>Total</span>
                <span className="tabular-nums">{units.volume(preview.totalMl)}</span>
              </div>
              <div className="flex justify-between text-xs text-muted-foreground">
                <span>
                  Approx.{" "}
                  {preview.totalMl > 0
                    ? ((100 * preview.ethanolMl) / preview.totalMl).toFixed(1)
                    : 0}
                  % ABV before ice
                </span>
                <span className="tabular-nums">{standardDrinks.toFixed(1)} standard drinks</span>
              </div>
            </div>

            {strong && (
              <Alert variant="destructive">
                <AlertTriangle className="h-4 w-4" />
                <AlertDescription>Strong pour — over 2 standard drinks</AlertDescription>
              </Alert>
            )}

            {/* The operator can take these off the screen entirely; until now
                the settings were saved and then ignored. */}
            {display.show_size && (
              <div className="space-y-2 pt-2">
                <div className="flex justify-between text-sm">
                  <span>Size</span>
                  <span className="text-muted-foreground">
                    {selectedSize.label} ({units.volume(selectedSize.ml)})
                  </span>
                </div>
                <Slider
                  value={[sizeIndex]}
                  onValueChange={(val: number | readonly number[]) => {
                    const idx = Array.isArray(val) ? val[0] : (val as number);
                    setSizeLabel(sizes[idx]?.label ?? "Standard");
                  }}
                  min={0}
                  max={sizes.length - 1}
                  step={1}
                  disabled={busy}
                />
              </div>
            )}

            {/* The stepped ladder where the operator offers choices, and the
                plain Double switch where they want one simple control. Both do
                the same thing: move the base spirit and leave mixers alone. */}
            {display.show_strength ? (
              <div className="space-y-2 pt-2">
                <div className="flex justify-between text-sm">
                  <span>Strength</span>
                  <span className="text-muted-foreground">{ladder[strengthRung].label}</span>
                </div>
                <Slider
                  value={[strengthRung]}
                  onValueChange={(val: number | readonly number[]) =>
                    setRung(Array.isArray(val) ? val[0] : (val as number))
                  }
                  min={0}
                  max={ladder.length - 1}
                  step={1}
                  disabled={busy}
                />
              </div>
            ) : display.show_double ? (
              <div className="flex items-center justify-between pt-1">
                <label htmlFor={`double-${drink.id}`} className="text-sm">
                  Double
                </label>
                <Switch
                  id={`double-${drink.id}`}
                  checked={isDouble}
                  onCheckedChange={setIsDouble}
                  disabled={busy}
                />
              </div>
            ) : null}

            {/* Set-up first, and on the card rather than only in the prompt,
                because this is where somebody decides whether they fancy a
                drink that wants a shaker fetched -- while the choice is still
                theirs, rather than with their thumb on the button. */}
            {toSetUp && (
              <div className="rounded-md border bg-muted/40 p-3">
                <p className="mb-2 flex items-center gap-1.5 text-sm font-medium">
                  <Hand className="h-3.5 w-3.5" />
                  You set up
                </p>
                <FinishingSteps steps={method.before} byHand={method.beforeByHand} garnish={null} />
              </div>
            )}

            {toFinish && (
              <div className="rounded-md border bg-muted/40 p-3">
                <p className="mb-2 flex items-center gap-1.5 text-sm font-medium">
                  <Hand className="h-3.5 w-3.5" />
                  You finish it
                </p>
                <FinishingSteps
                  steps={method.after}
                  byHand={method.afterByHand}
                  garnish={garnish}
                />
              </div>
            )}
          </CardContent>
        </CollapsibleContent>
      </Collapsible>

      {/* The footer goes with the button rather than staying as an empty strip
          of padding: a card nobody can pour from ends at its last line. */}
      {mayPour && (
        <CardFooter className="justify-end">
          <Button
            className={`w-full active:!translate-y-0${
              pourState.phase === "pouring" ? " animate-pulse" : ""
            }`}
            variant={busy ? "secondary" : "default"}
            onMouseDown={pourState.phase === "idle" ? startPour : undefined}
            onMouseUp={pourState.phase === "countdown" ? cancelPour : undefined}
            onMouseLeave={pourState.phase === "countdown" ? cancelPour : undefined}
            onTouchStart={pourState.phase === "idle" ? startPour : undefined}
            onTouchEnd={pourState.phase === "countdown" ? cancelPour : undefined}
            disabled={!drink.available || nothingToPour || pourState.phase === "pouring"}
          >
            {buttonText}
          </Button>
        </CardFooter>
      )}
    </Card>
  );
}
