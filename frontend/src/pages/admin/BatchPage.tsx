import { guestChoices } from "@/lib/guestChoices";
import { useState, useEffect, useMemo } from "react";
import { toast } from "sonner";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import type { Drink } from "@/types";
import { fetchDrinks, pourDrink } from "@/api";
import { planPour, ozToMl } from "@/formula";
import { useUnits } from "@/hooks/useUnits";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useStatus } from "@/context/StatusContext";
import Thumb from "@/components/Thumb";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, FIELD_CLASS } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { TriangleAlert, CircleSlash, Hand } from "lucide-react";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";

/**
 * Pour a whole pitcher of one recipe.
 *
 * Ordinary pours are capped per ingredient so a mistyped recipe cannot empty a
 * bottle. A batch is a deliberate request for a lot of liquid, so it is exempt
 * from that ceiling -- but not from the machine's absolute failsafe, which is
 * why the amount is checked here before anything starts pumping.
 */
export default function BatchPage() {
  const { options } = useDisplayOptions();
  const { status } = useStatus();
  const [drinks, setDrinks] = useState<Drink[]>([]);
  const [loading, setLoading] = useState(true);
  const [drinkId, setDrinkId] = useState(0);
  // Held as null until someone types, so the field can show a real starting
  // amount that follows the unit -- a placeholder looked pre-filled but left
  // the field empty, which just disabled Dispense for no visible reason.
  const [typed, setTyped] = useState<string | null>(null);
  // Two ways to say the same thing: a number of drinks, or a volume. Servings
  // is usually the question being asked -- "enough for the table" -- and the
  // volume follows from the recipe's own size.
  const [mode, setMode] = useState<"servings" | "volume">("servings");
  const [servings, setServings] = useState("6");
  const [confirming, setConfirming] = useState(false);
  const [pouring, setPouring] = useState(false);

  const units = useUnits();

  useEffect(() => {
    fetchDrinks({ all: true })
      .then(setDrinks)
      .catch((err) => toast.error((err as Error).message))
      .finally(() => setLoading(false));
  }, []);

  useLiveRefresh(() => {
    fetchDrinks({ all: true })
      .then(setDrinks)
      .catch(() => undefined);
  });

  const unit = units.unit;
  // A pitcher, roughly: a quart in ounces, a litre in millilitres.
  const defaultAmount = options.metric ? "1000" : "32";
  const amount = typed ?? defaultAmount;
  const drink = drinks.find((d) => d.id === drinkId) || null;

  const totalMl = useMemo(() => {
    if (mode === "servings") {
      const n = Number(servings);
      if (!Number.isFinite(n) || n <= 0 || !drink) return 0;
      return n * drink.sugg_size;
    }
    const n = Number(amount);
    if (!Number.isFinite(n) || n <= 0) return 0;
    return options.metric ? n : ozToMl(n);
  }, [mode, servings, amount, options.metric, drink]);

  // Same planner the drink cards use, so a batch is simply a very large pour
  // of the same recipe rather than a second interpretation of it.
  const plan = useMemo(
    () =>
      drink && totalMl > 0
        ? planPour(drink.ingredients, {
            targetMl: totalMl,
            // Same strength setting as a single drink, so a pitcher tastes
            // like the drinks it is standing in for.
            standardPourMl: options.standard_pour_ml,
          })
        : null,
    [drink, totalMl, options.standard_pour_ml]
  );

  const biggest = plan ? Math.max(0, ...plan.pours.map((p) => p.ml)) : 0;
  const overFailsafe = biggest > options.max_dispense_ml;

  const show = units.volume;

  /**
   * Why Dispense is unavailable, in the order a person works through the form.
   * A disabled button with no explanation is just a dead end -- if the machine
   * will not pour, the screen has to say what to do about it.
   */
  const blockReason = (() => {
    if (!drink) return "Pick a recipe to get started.";
    if (guestChoices(drink).length)
      return "This recipe needs a guest decision. Order individually or load the requested bottle.";
    if (totalMl <= 0) {
      return mode === "servings"
        ? "Enter how many drinks to make."
        : `Enter how much to make, in ${unit}.`;
    }
    if (!plan || plan.pours.length === 0) {
      return plan && plan.byHand.length > 0
        ? "Nothing here is loaded in a dispenser, so the machine has nothing to pour."
        : "None of this recipe's ingredients are loaded in a dispenser.";
    }
    if (overFailsafe) {
      return `That needs ${show(biggest)} of one ingredient, over the machine's ${show(
        options.max_dispense_ml
      )} limit. Make it in two smaller batches.`;
    }
    if (status?.busy) return "The machine is busy right now.";
    return null;
  })();

  const blocked = blockReason !== null;

  const handlePour = async () => {
    if (!drink || !plan) return;
    setConfirming(false);
    setPouring(true);
    try {
      await pourDrink(drink.id, plan.pours, { batch: true });
      toast.success(`Poured ${show(plan.totalMl)} of ${drink.name}`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setPouring(false);
      // The biggest pour the machine does, so the biggest change to what is
      // left -- and this page lists what is makeable. Quietly: a refresh that
      // fails should leave the list that is already on screen.
      fetchDrinks({ all: true })
        .then(setDrinks)
        .catch(() => undefined);
    }
  };

  if (loading) {
    return <Waiting />;
  }

  return (
    <PageShell title="Batch pour">
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">What to make</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="batch-recipe">Recipe</Label>
            <div className="flex items-center gap-3">
              {drink && <Thumb item={drink} size={40} />}
              <select
                id="batch-recipe"
                className={FIELD_CLASS}
                value={drinkId}
                onChange={(e) => setDrinkId(Number(e.target.value))}
              >
                <option value={0}>-- Pick a recipe --</option>
                {drinks.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              variant={mode === "servings" ? "secondary" : "ghost"}
              onClick={() => setMode("servings")}
            >
              By servings
            </Button>
            <Button
              type="button"
              size="sm"
              variant={mode === "volume" ? "secondary" : "ghost"}
              onClick={() => setMode("volume")}
            >
              By volume
            </Button>
          </div>

          {mode === "servings" ? (
            <div className="space-y-2">
              <Label htmlFor="batch-servings">How many drinks</Label>
              <Input
                id="batch-servings"
                type="number"
                min={1}
                step={1}
                value={servings}
                onChange={(e) => setServings(e.target.value)}
                onFocus={(e) => e.target.select()}
              />
              <p className="text-xs text-muted-foreground">
                {drink
                  ? `${drink.name} is ${show(drink.sugg_size)} a serving, so this makes ${
                      totalMl > 0 ? show(totalMl) : "--"
                    }.`
                  : "Pick a recipe and this works out the volume from its serving size."}
              </p>
            </div>
          ) : (
            <div className="space-y-2">
              <Label htmlFor="batch-amount">Total volume ({unit})</Label>
              <Input
                id="batch-amount"
                type="number"
                min={0}
                step={options.metric ? 10 : 1}
                value={amount}
                onChange={(e) => setTyped(e.target.value)}
                onFocus={(e) => e.target.select()}
              />
              <p className="text-xs text-muted-foreground">
                The finished volume, shared out in the recipe's proportions.
              </p>
            </div>
          )}
        </CardContent>
      </Card>

      {plan && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">What will happen</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {plan.missing.length > 0 && (
              <Alert variant="destructive">
                <CircleSlash />
                <AlertTitle>Not loaded</AlertTitle>
                <AlertDescription>
                  {plan.missing.map((i) => i.name).join(", ")} — load{" "}
                  {plan.missing.length === 1 ? "it" : "them"} or the batch will be short.
                </AlertDescription>
              </Alert>
            )}

            {overFailsafe && (
              <Alert variant="destructive">
                <TriangleAlert />
                <AlertTitle>Too much for one pour</AlertTitle>
                <AlertDescription>
                  That works out to {show(biggest)} of a single ingredient, over the machine's{" "}
                  {show(options.max_dispense_ml)} limit. Pour it in two smaller batches.
                </AlertDescription>
              </Alert>
            )}

            <div className="space-y-1">
              {plan.pours.map((p) => (
                <div key={p.ingredient_id} className="flex justify-between gap-4">
                  <span className="truncate">{p.name}</span>
                  <span className="shrink-0 tabular-nums font-medium">{show(p.ml)}</span>
                </div>
              ))}
            </div>

            {plan.byHand.length > 0 && (
              <>
                <Separator />
                <div className="space-y-1">
                  <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    <Hand className="h-3 w-3" />
                    Add by hand afterwards
                  </span>
                  {plan.byHand.map((i) => (
                    <div key={i.name} className="flex justify-between gap-4">
                      <span className="truncate">{i.name}</span>
                      <span className="shrink-0 tabular-nums">{show(i.scaledMl)}</span>
                    </div>
                  ))}
                </div>
              </>
            )}

            <Separator />
            <div className="flex justify-between gap-4 font-medium">
              <span>Machine pours</span>
              <span className="tabular-nums">
                {show(plan.pours.reduce((sum, p) => sum + p.ml, 0))}
              </span>
            </div>
          </CardContent>
        </Card>
      )}

      <div className="flex items-center justify-between gap-4">
        <span className="text-sm text-muted-foreground">{blockReason}</span>
        <Button
          onClick={() => setConfirming(true)}
          disabled={blocked || pouring}
          className="min-w-[140px] shrink-0"
        >
          {pouring ? "Pouring..." : "Dispense"}
        </Button>
      </div>

      <AlertDialog open={confirming} onOpenChange={setConfirming}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              Pour {plan ? show(plan.totalMl) : ""} of {drink?.name}?
            </AlertDialogTitle>
            <AlertDialogDescription>
              The machine will start pumping as soon as you confirm. Before it does, check:
            </AlertDialogDescription>
            <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
              <li>
                A container that holds at least{" "}
                <strong className="text-foreground">{plan ? show(plan.totalMl) : ""}</strong> is
                under the spout.
              </li>
              <li>
                Every bottle has enough left — the largest single pour is{" "}
                <strong className="text-foreground">{show(biggest)}</strong>.
              </li>
              <li>Nobody is about to walk off with the glass.</li>
              {plan && plan.byHand.length > 0 && (
                <li>
                  {plan.byHand.length === 1
                    ? "One ingredient"
                    : `${plan.byHand.length} ingredients`}{" "}
                  still need adding by hand afterwards.
                </li>
              )}
            </ul>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={handlePour}>Pour it</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </PageShell>
  );
}
