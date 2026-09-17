import { useState, useEffect, useMemo } from "react";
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
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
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
  onPour: (drink: Drink, pours: { ingredient_id: number; ml: number }[]) => void;
  defaultDelay?: number;
}

export default function DrinkCard({ drink, onPour, defaultDelay = 3 }: DrinkCardProps) {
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
    phase: "idle" | "countdown" | "pouring" | "finishing";
    delay: number;
  }>({ phase: "idle", delay: defaultDelay });

  // The taster rung is optional: a machine set up for full drinks should not
  // offer a quarter pour just because the ladder defines one.
  const sizes = useMemo(
    () => sizeLadder(drink.sugg_size).filter((s) => display.show_taster || s.label !== "Taster"),
    [drink.sugg_size, display.show_taster]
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

  const standardDrinks = plan.ethanolMl / STD_DRINK_ML;
  const strong = standardDrinks > 2;

  // A recipe the machine cannot contribute anything to is not a pour.
  const nothingToPour = plan.pours.length === 0;

  useEffect(() => {
    if (pourState.phase !== "countdown") return;
    const interval = setInterval(() => {
      setPourState((prev) =>
        prev.delay <= 1 ? { phase: "pouring", delay: 0 } : { ...prev, delay: prev.delay - 1 }
      );
    }, 500);
    return () => clearInterval(interval);
  }, [pourState.phase]);

  useEffect(() => {
    if (pourState.phase !== "pouring") return;
    let cancelled = false;
    (async () => {
      const pours = plan.pours;
      await onPour(drink, pours);
      if (cancelled) return;
      // Anything left for a person to do is worth showing before resetting.
      setPourState(
        plan.byHand.length || drink.steps.length
          ? { phase: "finishing", delay: 0 }
          : { phase: "idle", delay: defaultDelay }
      );
    })();
    return () => {
      cancelled = true;
    };
  }, [pourState.phase, drink, plan, onPour, defaultDelay]);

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
          : pourState.phase === "finishing"
            ? "Done"
            : `Hold to pour${batchSuffix}`;

  const busy = pourState.phase === "countdown" || pourState.phase === "pouring";
  const imgSrc = themedImage(
    drink.image_light,
    drink.image_dark,
    theme,
    "/images/drinks/default.svg"
  );

  return (
    <Card className={`w-[350px] shrink-0${drink.available ? "" : " opacity-60"}`}>
      <Collapsible open={isExpanded} onOpenChange={busy ? undefined : setIsExpanded}>
        <CollapsibleTrigger
          render={<div />}
          nativeButton={false}
          className="w-full cursor-pointer text-left"
        >
          <CardHeader>
            <img src={imgSrc} alt={drink.name} className="mx-auto w-[200px] rounded-lg" />
            <CardTitle className="pt-2 text-xl">{drink.name}</CardTitle>
            {plan.missing.length > 0 && (
              <p className="flex items-start gap-1.5 pt-1 text-sm text-destructive">
                <CircleSlash className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>Out of {plan.missing.map((i) => i.name).join(", ")}</span>
              </p>
            )}
          </CardHeader>
        </CollapsibleTrigger>

        <CollapsibleContent>
          <CardContent className="space-y-3">
            <CardDescription>{drink.desc}</CardDescription>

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
                  {/* No amounts here: you load a dispenser with a bottle, and a
                      recipe amount -- least of all a ratio in parts -- says
                      nothing about that. */}
                  <ul className="mt-1 ml-4 list-disc">
                    {plan.missing.map((i) => (
                      <li key={i.ingredient_id}>{i.name}</li>
                    ))}
                  </ul>
                </AlertDescription>
              </Alert>
            )}

            <div className="space-y-1 pt-2">
              {plan.pours.map((p) => (
                <div
                  key={p.ingredient_id}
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
                <span className="tabular-nums">{units.volume(plan.totalMl)}</span>
              </div>
              <div className="flex justify-between text-xs text-muted-foreground">
                <span>Alcohol</span>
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

            {(plan.byHand.length > 0 || drink.steps.length > 0 || garnish) && (
              <div className="rounded-md border bg-muted/40 p-3">
                <p className="mb-2 flex items-center gap-1.5 text-sm font-medium">
                  <Hand className="h-3.5 w-3.5" />
                  You finish it
                </p>
                {drink.steps.length > 0 ? (
                  <ol className="ml-4 list-decimal space-y-1 text-sm text-muted-foreground">
                    {drink.steps.map((s) => (
                      <li key={s.id}>{s.text}</li>
                    ))}
                    {garnish && <li>{garnish}</li>}
                  </ol>
                ) : (
                  <ul className="ml-4 list-disc space-y-1 text-sm text-muted-foreground">
                    {plan.byHand
                      .filter((i) => i.type !== "garnish")
                      .map((i) => (
                        <li key={i.ingredient_id}>
                          Add {measurableAmount(i, i.scaledMl, units.metric)} {i.name}
                        </li>
                      ))}
                    {garnish && <li>{garnish}</li>}
                  </ul>
                )}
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
            className={`w-[160px] active:!translate-y-0${
              pourState.phase === "pouring" ? " animate-pulse" : ""
            }`}
            variant={busy || pourState.phase === "finishing" ? "secondary" : "default"}
            onMouseDown={pourState.phase === "idle" ? startPour : undefined}
            onMouseUp={pourState.phase === "countdown" ? cancelPour : undefined}
            onMouseLeave={pourState.phase === "countdown" ? cancelPour : undefined}
            onTouchStart={pourState.phase === "idle" ? startPour : undefined}
            onTouchEnd={pourState.phase === "countdown" ? cancelPour : undefined}
            onClick={
              pourState.phase === "finishing"
                ? () => setPourState({ phase: "idle", delay: defaultDelay })
                : undefined
            }
            disabled={!drink.available || nothingToPour || pourState.phase === "pouring"}
          >
            {buttonText}
          </Button>
        </CardFooter>
      )}
    </Card>
  );
}
