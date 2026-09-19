import { useNavigate } from "react-router-dom";
import { useCallback, useState, useEffect, useMemo } from "react";
import { toast } from "sonner";
import { FlaskConical, Search, Sparkles, X } from "lucide-react";
import type { BacEstimate, Drink, DrinkIngredient } from "@/types";
import DrinkCard from "@/components/DrinkCard";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { fetchDrinks, fetchMyBac, fetchTrending, pourDrink } from "@/api";
import { pickLuckyOutcome } from "@/lib/lucky";
import { useMayPour } from "@/hooks/useMayPour";
import type { LuckyChoice } from "@/lib/lucky";
import LuckyModal from "@/components/LuckyModal";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import MainNav from "@/components/MainNav";
import CutOffModal from "@/components/CutOffModal";
import OverfillModal from "@/components/OverfillModal";
import FinishModal from "@/components/FinishModal";
import { useSound } from "@/hooks/useSound";
import { garnishStep } from "@/formula";
import { overflows, scaledToFit, totalMl, type Pour } from "@/lib/fill";
import { useAuth } from "@/context/AuthContext";
import Waiting from "@/components/Waiting";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

const POPULAR_COUNT = 5;

/** Bucket for recipes with no style of their own. Always sorts last. */
const UNFILED = "Other";

/**
 * A full-bleed band rather than a line of centred text.
 *
 * With eighty-odd cards in a wrapping grid, a heading that is merely bigger
 * text gets lost between rows -- the eye needs an edge to catch on to tell
 * where one section stops and the next starts.
 */
function SectionBanner({ title, count }: { title: string; count: number }) {
  return (
    <div className="-mx-4 mb-6 flex items-baseline justify-between gap-4 border-y border-border bg-foreground/[0.07] px-4 py-3">
      <h2 className="text-sm font-bold tracking-[0.14em] text-foreground uppercase">{title}</h2>
      <span className="shrink-0 text-xs tabular-nums text-muted-foreground">
        {count} {count === 1 ? "drink" : "drinks"}
      </span>
    </div>
  );
}

/** Name, style, description, and every ingredient a drink names or pours. */
function searchText(drink: Drink): string {
  const ingredients = drink.ingredients.flatMap((i) =>
    i.poured_as ? [i.name, i.poured_as.name] : [i.name]
  );
  return [drink.name, drink.style, drink.desc, ...ingredients].join(" ").toLowerCase();
}

/** How far back "popular" looks when there is enough history to say. */
const TRENDING_HOURS = 24 * 7;

export default function HomePage() {
  const { options: display } = useDisplayOptions();
  const { session } = useAuth();
  // Whether this screen may pour, and why not. The cards drop their buttons on
  // the same answer; this page is where the reason gets said out loud.
  const { may: mayPour, why: whyNot, refusal } = useMayPour();
  const navigate = useNavigate();
  const [drinks, setDrinks] = useState<Drink[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [showUnavailable, setShowUnavailable] = useState(false);
  const [recent, setRecent] = useState<Map<number, number>>(new Map());
  // What the last press of "feeling lucky" turned out to mean. The modal owns
  // the pour from here: putting a card on the menu and leaving it there made a
  // surprise into an errand.
  const [cutOff, setCutOff] = useState<BacEstimate | null>(null);
  //: Being turned down in front of a room is the moment the tone matters
  //: most, and the modal's tone only reaches whoever is looking at it.
  const cutOffSound = useSound(String(display.sound_bac_cutoff ?? ""));
  const [lucky, setLucky] = useState<LuckyChoice<Drink> | null>(null);
  // A drink that is bigger than the glass in somebody's hand, held back until
  // they have said what to do about it. `byHand` rides along untouched: the
  // question is how much the machine pours, and a smaller drink still needs
  // the same shake.
  type ByHand = (DrinkIngredient & { scaledMl: number })[];
  const [tooBig, setTooBig] = useState<{ drink: Drink; pours: Pour[]; byHand: ByHand } | null>(
    null
  );
  // A drink that has just poured and is not finished. Held here rather than on
  // the card because the card cannot tell: `onPour` resolves the same way for
  // a drink that poured and for one the glass was too small for, and the
  // resized pour is sent from this page and never goes back through the card
  // at all.
  const [finish, setFinish] = useState<{ drink: Drink; byHand: ByHand } | null>(null);

  /**
   * The menu. Re-read after every pour, because pouring changes it.
   *
   * A drink is on the menu when everything in it is loaded and not empty, and
   * the pour that empties a bottle takes every drink using it off -- see
   * `state_of` in levels.py. Without reading back, the card that just emptied
   * the gin stays pressable and the next press is a refusal nobody was warned
   * about.
   */
  const load = useCallback((quietly = false) => {
    fetchDrinks()
      .then((data) => {
        setDrinks(data);
        setLoading(false);
      })
      .catch((err: Error) => {
        // A refresh that fails leaves the menu that is already on screen. The
        // first load has nothing to leave, so it says so.
        if (!quietly) setError(err.message);
        setLoading(false);
      });
  }, []);

  useEffect(() => load(), [load]);

  // A drink edited, a bottle changed, a price set: all of it happens on a
  // tablet that is not this one, and nobody is standing here to reload.
  useLiveRefresh(() => load(true));

  useEffect(() => {
    // What is going well this week, which is a different question from what
    // has been poured most since the machine was built. Nothing depends on it
    // arriving -- the all-time count stands in until it does, and forever if
    // it never does.
    fetchTrending({ hours: TRENDING_HOURS })
      .then((t) => setRecent(new Map(t.drinks.map((d) => [d.drink_id, d.count]))))
      .catch(() => undefined);
  }, []);

  const handlePour = async (drink: Drink, pours: Pour[], byHand: ByHand) => {
    // Asked before pouring rather than after being refused: the machine has
    // known how big the glass is since it learned whose it is, and a guest
    // should meet this as a question about their drink rather than as a pour
    // that failed. The server refuses it too, for the browser that did not
    // ask.
    if (overflows(totalMl(pours), session.glass_capacity_ml)) {
      setTooBig({ drink, pours, byHand });
      return;
    }
    await sendPour(drink, pours, byHand);
  };

  const sendPour = async (drink: Drink, pours: Pour[], byHand: ByHand) => {
    try {
      await pourDrink(drink.id, pours);
      toast.success(`${drink.name} poured!`);
      // Only once something is actually in the glass, and only when there is
      // something left to do with it. A drink the machine finishes by itself
      // gets nothing: a modal that says "nothing to do" is how people learn to
      // dismiss the one that matters.
      if (
        byHand.length > 0 ||
        drink.steps.length > 0 ||
        garnishStep(drink.ingredients, drink.steps)
      )
        setFinish({ drink, byHand });
      // What is left has moved, and with it what is still on the menu.
      load(true);
    } catch (err) {
      // A refusal might be the bar's own limit rather than a fault, and that
      // deserves a better answer than a red toast. Asked rather than parsed
      // out of the message: the server decides, and the question is only put
      // when a pour has already failed, so it costs nothing in the normal
      // case. If it turns out not to be that, the toast happens as before.
      if (await showCutOffIfThatWasIt()) return;
      toast.error(`Pour failed: ${(err as Error).message}`);
    }
  };

  const showCutOffIfThatWasIt = async () => {
    const cutoff = Number(display.bac_cutoff ?? 0);
    if (cutoff <= 0 || !session.authenticated) return false;
    try {
      const estimate = await fetchMyBac();
      if (estimate.bac < cutoff) return false;
      setCutOff(estimate);
      cutOffSound();
      return true;
    } catch {
      return false;
    }
  };

  const haystacks = useMemo(() => new Map(drinks.map((d) => [d.id, searchText(d)])), [drinks]);

  const visible = useMemo(() => {
    const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return drinks.filter((d) => {
      if (!showUnavailable && !d.available) return false;
      if (!terms.length) return true;
      const haystack = haystacks.get(d.id) ?? "";
      return terms.every((t) => haystack.includes(t));
    });
  }, [drinks, query, showUnavailable, haystacks]);

  const hiddenCount = drinks.filter((d) => !d.available).length;
  const pourable = useMemo(() => drinks.filter((d) => d.available), [drinks]);
  const searching = query.trim().length > 0;

  // Popular sits above the fold when browsing, but gets in the way of results.
  const trending = recent.size > 0;
  const score = (d: Drink) => (trending ? (recent.get(d.id) ?? 0) : d.pour_count);
  const popular = searching
    ? []
    : visible
        .filter((d) => d.available && score(d) > 0)
        .sort((a, b) => score(b) - score(a))
        .slice(0, POPULAR_COUNT);
  const popularIds = new Set(popular.map((d) => d.id));

  // Shown once. A card that appears twice in one grid reads as a fault.
  const rest = visible.filter((d) => !popularIds.has(d.id));
  const byStyle: Record<string, Drink[]> = {};
  for (const d of rest) {
    const style = d.style || UNFILED;
    (byStyle[style] ||= []).push(d);
  }

  // In the order the menu was arranged, not the order the drinks happened to
  // arrive in. Each section carries its own rank; unfiled drinks have none and
  // sit at the end, where they have always been shown.
  const rankOf = new Map<string, number>();
  for (const d of rest) {
    const style = d.style || UNFILED;
    if (!rankOf.has(style)) rankOf.set(style, d.style_id ? d.style_rank : Number.MAX_SAFE_INTEGER);
  }
  const sections = Object.entries(byStyle).sort(([a], [b]) => {
    const rank = (rankOf.get(a) ?? 0) - (rankOf.get(b) ?? 0);
    return rank !== 0 ? rank : a.localeCompare(b, undefined, { sensitivity: "base" });
  });

  // `items-start`, or a flex row stretches every card to the height of the
  // tallest. One card expanded left its whole row standing that tall with
  // nothing in the extra -- four empty columns, which reads as four cards that
  // failed to load rather than as one card that opened.
  const renderCards = (list: Drink[]) => (
    <div className="flex flex-wrap items-start justify-center gap-4">
      {list.map((d) => (
        <DrinkCard key={d.id} drink={d} onPour={handlePour} />
      ))}
    </div>
  );

  return (
    <>
      {/* A drink nobody chose, poured on purpose. Owns the warning and the
          pour, so the surprise does not turn into an errand. */}
      {lucky && (
        <LuckyModal choice={lucky} onClose={() => setLucky(null)} onPoured={() => load(true)} />
      )}

      {/* Bigger than the glass they are holding. Offers the same drink at a
          size that fits, which is the only answer that is still their drink. */}
      {tooBig && (
        <OverfillModal
          drinkName={tooBig.drink.name}
          wanted={totalMl(tooBig.pours)}
          capacity={session.glass_capacity_ml}
          fits={scaledToFit(tooBig.pours, session.glass_capacity_ml)}
          onPour={(pours) => {
            setTooBig(null);
            void sendPour(tooBig.drink, pours, tooBig.byHand);
          }}
          onClose={() => setTooBig(null)}
        />
      )}

      {/* The half of the drink the machine cannot make, said at the one moment
          it is about the glass in somebody's hand. The card carries the same
          instructions, but behind a tap nobody has to make to pour. */}
      {finish && (
        <FinishModal
          drinkName={finish.drink.name}
          steps={finish.drink.steps}
          byHand={finish.byHand}
          garnish={garnishStep(finish.drink.ingredients, finish.drink.steps)}
          onClose={() => setFinish(null)}
        />
      )}

      {/* The bar's own limit, declining kindly. The server has already
          refused; this is what stops that reading as a fault. */}
      {cutOff && (
        <CutOffModal
          estimate={cutOff}
          cutoff={Number(display.bac_cutoff ?? 0)}
          onClose={() => setCutOff(null)}
        />
      )}

      {/* The title bar, with the menu's own controls in it. One row: these
          were a second sticky bar directly underneath, which spent a whole
          row of a tablet on a search box and left two bars arguing about the
          top of the screen. */}
      <MainNav>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-40 flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search drinks or ingredients"
              aria-label="Search drinks or ingredients"
              className="pl-9"
            />
            {query && (
              <Button
                variant="ghost"
                size="icon"
                aria-label="Clear search"
                onClick={() => setQuery("")}
                className="absolute top-1/2 right-1 h-7 w-7 -translate-y-1/2"
              >
                <X className="h-3.5 w-3.5" />
              </Button>
            )}
          </div>

          {/* Shotbot mode, which was a setting long before it was a screen.
              Beside Feeling lucky because it is the same kind of thing: one
              press, no choosing, straight in the glass. */}
          {display.use_shotbot_ui && (
            <Button
              variant="outline"
              size="lg"
              className="shrink-0"
              onClick={() => navigate("/shots")}
            >
              <FlaskConical className="mr-1.5 h-4 w-4" />
              Shots
            </Button>
          )}

          {/* Pours on the spot once somebody presses it, so it goes with the
              pour buttons rather than offering a drink this screen cannot
              make. */}
          {mayPour && display.show_feeling_lucky && pourable.length > 0 && (
            <Button
              variant="outline"
              size="lg"
              className="shrink-0"
              onClick={() => {
                // Offered rather than poured on the spot: a drink arriving in a
                // glass nobody is holding is a puddle. The modal says so, then
                // pours when somebody presses the button.
                setLucky(
                  pickLuckyOutcome(pourable, null, {
                    enabled: Boolean(display.bill_murray),
                    chance: Number(display.bill_murray_chance ?? 0),
                    ingredientId: Number(display.tequila_ingredient_id ?? 0),
                  })
                );
                setQuery("");
              }}
            >
              <Sparkles className="mr-1.5 h-4 w-4" />
              <span className="hidden sm:inline">Feeling lucky</span>
              <span className="sm:hidden">Lucky</span>
            </Button>
          )}

          <label className="flex shrink-0 cursor-pointer items-center gap-2 text-sm">
            <Switch checked={showUnavailable} onCheckedChange={setShowUnavailable} />
            <span>
              Show all
              {hiddenCount > 0 && !showUnavailable && (
                <span className="ml-1 text-muted-foreground">({hiddenCount})</span>
              )}
            </span>
          </label>
        </div>
      </MainNav>

      {/* Said once, at the top, rather than on every card: the cards have no
          pour button at all, and a menu with nothing to press on it is a
          puzzle until somebody says why. */}
      {whyNot !== null && (
        <div className="border-b bg-muted/50 px-4 py-2 text-center text-sm text-muted-foreground">
          {refusal}
        </div>
      )}

      {/* Who the machine currently thinks is standing here. Without it a tap
          is a toast that fades, and nobody can tell whether their drinks are
          being logged to them or to the last person holding that glass. */}
      {session.role === "guest" && session.authenticated && (
        <div className="border-b bg-primary/5 px-4 py-2 text-center text-sm">
          Pouring for <span className="font-medium">{session.user}</span>
        </div>
      )}

      {error && (
        <div className="p-4">
          <Alert variant="destructive">
            <AlertDescription className="flex items-center justify-between">
              {error}
              <button onClick={() => setError(null)} className="text-sm underline">
                Dismiss
              </button>
            </AlertDescription>
          </Alert>
        </div>
      )}

      {loading ? (
        <Waiting />
      ) : (
        <div className="space-y-10 px-4 py-6">
          {popular.length > 0 && (
            <section>
              <SectionBanner
                title={trending ? "Popular this week" : "Popular"}
                count={popular.length}
              />
              {renderCards(popular)}
            </section>
          )}

          {searching && visible.length > 0 && (
            <p className="text-center text-sm text-muted-foreground">
              {visible.length} {visible.length === 1 ? "drink" : "drinks"} matching &ldquo;
              {query.trim()}&rdquo;
            </p>
          )}

          {sections.map(([style, styleDrinks]) => (
            <section key={style}>
              <SectionBanner
                title={style.charAt(0).toUpperCase() + style.slice(1)}
                count={styleDrinks.length}
              />
              {renderCards(styleDrinks)}
            </section>
          ))}

          {visible.length === 0 && !error && (
            <div className="space-y-3 pt-8 text-center">
              <p className="text-lg text-muted-foreground">
                {searching
                  ? `Nothing matches “${query.trim()}”.`
                  : "Nothing can be poured with what's loaded."}
              </p>
              {searching && !showUnavailable && hiddenCount > 0 && (
                <Button variant="outline" onClick={() => setShowUnavailable(true)}>
                  Search all {drinks.length} drinks
                </Button>
              )}
              {!searching && !showUnavailable && hiddenCount > 0 && (
                <Button variant="outline" onClick={() => setShowUnavailable(true)}>
                  Show all {drinks.length} drinks
                </Button>
              )}
            </div>
          )}
        </div>
      )}
    </>
  );
}
