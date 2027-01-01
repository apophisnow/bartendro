import MenuImage from "@/components/MenuImage";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { pourDrink } from "@/api";
import { methodSplit } from "@/lib/method";
import { garnishStep, planPour, sizeLadder, themedImage } from "@/formula";
import { useTheme } from "@/context/ThemeContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useAuth } from "@/context/AuthContext";
import { useUnits } from "@/hooks/useUnits";
import { overflows, scaledToFit, totalMl, type Pour } from "@/lib/fill";
import { useSound } from "@/hooks/useSound";
import type { Drink } from "@/types";
import type { LuckyChoice } from "@/lib/lucky";
import ModalShell from "@/components/ModalShell";
import FinishingSteps from "@/components/FinishingSteps";
import { Button } from "@/components/ui/button";
import { GlassWater, Hand, Sparkles } from "lucide-react";

/**
 * A drink you did not choose, poured on purpose.
 *
 * Feeling lucky used to put a card on the menu and leave it there, which meant
 * a surprise you then had to go and find, expand and pour -- by which point it
 * is not a surprise, it is an errand. This asks once and pours.
 *
 * The warning is the point of the modal. A drink arriving in a glass nobody is
 * holding is a puddle, so the sequence is: say what is about to happen, wait
 * for a deliberate press, then pour. There is no countdown afterwards and no
 * second confirmation -- the press was the confirmation, and a machine that
 * asks twice teaches people to stop reading.
 */

/** What the operator can drop in to replace the shipped silhouette. */
const MURRAY_PHOTO = "/images/bill-murray.jpg";
const MURRAY_FALLBACK = "/images/bill-murray.svg";

type Phase = "asking" | "pouring" | "done";

export default function LuckyModal({
  choice,
  onClose,
  onPoured,
}: {
  choice: LuckyChoice<Drink>;
  onClose: () => void;
  /** Something was poured, so what is left has moved and so has the menu. */
  onPoured?: () => void;
}) {
  const [phase, setPhase] = useState<Phase>("asking");
  const { resolved: theme } = useTheme();
  const { options: display } = useDisplayOptions();
  const { session } = useAuth();
  const units = useUnits();
  const isMurray = choice.kind === "tequila";
  const drink = choice.drink;

  // A standard serving at recipe strength. Feeling lucky is not the place to
  // offer a size ladder: the whole proposition is not choosing.
  const plan = useMemo(() => {
    if (!drink) return null;
    const standard =
      sizeLadder(drink.sugg_size).find((s) => s.label === "Standard") ??
      sizeLadder(drink.sugg_size)[0];
    return planPour(drink.ingredients, {
      targetMl: standard?.ml,
      strength: 1,
      standardPourMl: display.standard_pour_ml,
    });
  }, [drink, display.standard_pour_ml]);

  // What is left for a person to do. Worth more here than anywhere: feeling
  // lucky is the one pour where nobody read anything about the drink first, so
  // this is the only place it can be said at all.
  const garnish = useMemo(
    () => (drink ? garnishStep(drink.ingredients, drink.steps) : null),
    [drink]
  );
  // Split at the pour like the card and the finishing modal, so all three of
  // them agree -- see `FinishingSteps`. Lucky never offers a drink that has to
  // be set up first, because the page filters those out of what it picks from,
  // so `before` is always empty here. Splitting anyway keeps this component
  // right on its own terms rather than right because of a filter in another
  // file, which is the kind of agreement that quietly stops holding.
  const method = useMemo(
    () => (drink ? methodSplit(drink, plan?.byHand ?? []) : null),
    [drink, plan?.byHand]
  );
  const toFinish = Boolean(
    drink && ((method?.afterByHand.length ?? 0) > 0 || (method?.after.length ?? 0) > 0 || garnish)
  );

  const title = isMurray ? "Tequila" : (drink?.name ?? "A drink");
  const image = drink
    ? themedImage(drink.image_light, drink.image_dark, theme, "/images/drinks/default.svg")
    : MURRAY_PHOTO;

  // What was going to be poured, before the glass gets a say. A shot has no
  // recipe behind it, so it is one line rather than a plan.
  const wanted: Pour[] = useMemo(
    () =>
      isMurray
        ? [{ ingredient_id: choice.ingredientId, ml: display.shot_size }]
        : (plan?.pours ?? []),
    [isMurray, choice, display.shot_size, plan]
  );

  // Feeling lucky is the one screen with no size ladder on it -- the whole
  // proposition is not choosing -- so a drink too big for the glass is sized
  // down here rather than turned into a question. The press that follows is
  // still the confirmation, and the screen says what it is confirming.
  // Two outcomes, two clips. A shot of tequila you did not ask for is not the
  // same event as the drink the machine picked for you, and a bar that wants
  // a drum roll on one and nothing on the other should be able to say so.
  const luckySound = useSound(String(display.sound_lucky_drink ?? ""));
  const shotSound = useSound(String(display.sound_shot ?? ""));

  const capacity = session.glass_capacity_ml;
  const tooBig = overflows(totalMl(wanted), capacity);
  const pours = tooBig ? scaledToFit(wanted, capacity) : wanted;

  const pour = async () => {
    if (!pours) return;
    setPhase("pouring");
    try {
      if (isMurray) {
        // drink id 0 is a pour with no recipe behind it -- a shot. The machine
        // logs it as one, which is what it is.
        await pourDrink(0, pours);
      } else if (drink) {
        await pourDrink(drink.id, pours);
      }
      // After it poured, not before: this one is a flourish over a drink that
      // arrived, and playing it over a pour that failed would be the machine
      // celebrating nothing.
      (isMurray ? shotSound : luckySound)();
      setPhase("done");
      // The pour that empties a bottle takes every drink using it off the
      // menu, and the menu behind this modal is still showing the old one.
      onPoured?.();
    } catch (err) {
      toast.error((err as Error).message);
      // Back to asking rather than closing: they still have a glass under the
      // dispenser and may well want to try again.
      setPhase("asking");
    }
  };

  return (
    <ModalShell
      label={isMurray ? "A shot of tequila" : `Pour ${title}`}
      className="bg-background/80"
    >
      <div className="rounded-xl border bg-card p-6 text-center shadow-lg">
        {phase === "asking" && (
          <>
            <GlassWater className="mx-auto h-12 w-12 text-muted-foreground" aria-hidden />
            <h2 className="mt-3 text-xl font-bold">Put your glass under the dispenser</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Press pour and it starts straight away — there is no countdown, and the machine will
              not wait for you.
            </p>
            {tooBig && pours && (
              <p className="mt-2 text-sm text-muted-foreground">
                Sized to the {units.volume(capacity)} glass you are holding:{" "}
                {units.volume(totalMl(pours))}, mixed the same way.
              </p>
            )}
            {tooBig && !pours && (
              <p className="mt-2 text-sm text-muted-foreground">
                It will not fit the {units.volume(capacity)} glass you are holding, and it cannot be
                made smaller without leaving something out. Find a bigger glass.
              </p>
            )}
            <div className="mt-5 flex gap-2">
              <Button variant="secondary" className="flex-1" onClick={onClose}>
                Not yet
              </Button>
              <Button className="flex-1" onClick={pour} disabled={!pours}>
                <Sparkles className="mr-1.5 h-4 w-4" />
                Pour
              </Button>
            </div>
          </>
        )}

        {phase !== "asking" && (
          <>
            <MenuImage
              src={image}
              alt=""
              className="mx-auto h-44 w-44 rounded-lg object-cover"
              // The operator may drop a real photograph in beside the shipped
              // silhouette; nothing breaks if they never do.
              onError={(e) => {
                const img = e.currentTarget;
                if (isMurray && img.src.endsWith(MURRAY_PHOTO)) img.src = MURRAY_FALLBACK;
              }}
            />
            {isMurray ? (
              <p className="mt-4 text-base font-medium">
                Bill Murray hands you a shot of tequila and says{" "}
                <span className="italic">“No one will believe you!”</span>
              </p>
            ) : (
              <h2 className="mt-4 text-xl font-bold">
                {phase === "pouring" ? "Pouring" : "Poured"} {title}
              </h2>
            )}

            {phase === "pouring" ? (
              <div className="mt-4 flex items-center justify-center gap-2 text-sm text-muted-foreground">
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-primary border-t-transparent" />
                Hold still
              </div>
            ) : (
              <>
                {toFinish && drink && (
                  <div className="mt-4 rounded-md border bg-muted/40 p-3 text-left">
                    <p className="mb-2 flex items-center gap-1.5 text-sm font-medium">
                      <Hand className="h-3.5 w-3.5" />
                      You finish it
                    </p>
                    <FinishingSteps
                      steps={method?.after ?? []}
                      byHand={method?.afterByHand ?? []}
                      garnish={garnish}
                    />
                  </div>
                )}
                <Button className="mt-5 w-full" onClick={onClose}>
                  Thanks
                </Button>
              </>
            )}
          </>
        )}
      </div>
    </ModalShell>
  );
}
