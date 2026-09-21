import { useState, useEffect, useCallback, useRef } from "react";
import { toast } from "sonner";
import type { Container, DispenserInfo, GlassType, Ingredient } from "@/types";
import {
  fetchDispensers,
  fetchGlassTypes,
  fetchIngredients,
  refillContainer,
  retireContainer,
  saveContainer,
  scanContainer,
  watchScans,
  loadDispenser,
  unloadDispenser,
  listContainers,
  pointAtDispenser,
  dispenserOn,
  dispenserReverse,
  dispenserOff,
  dispenserTest,
  pourShot,
} from "@/api";
import { ChevronDown, Cylinder, Lightbulb } from "lucide-react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Button } from "@/components/ui/button";
import Thumb from "@/components/Thumb";
import { SaveStatus } from "@/components/OptionRows";
import IngredientSelect from "@/components/IngredientSelect";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useUnits } from "@/hooks/useUnits";
import BottleDialog from "@/components/BottleDialog";
import PartialFillDialog from "@/components/PartialFillDialog";
import ContainerDialog from "@/components/ContainerDialog";
import { reparentOrphans } from "@/lib/ingredientTree";
import { filledAgo, isDescribed, percentFull, vesselNames } from "@/lib/vessels";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

const STATUS_LABELS: Record<number, string> = {
  0: "Out",
  1: "OK",
  2: "Low",
};

/** The one of those three that is not a reason to fetch anything. */
const LEVEL_OK = 1;

/**
 * How full the vessel on this pump is, as something to glance at.
 *
 * Beside the pump's own label, because that is what somebody restocking reads
 * down: fifteen cards, and the question is which of them needs a hand. The
 * figures underneath say how much and where the warnings sit; this says which
 * row to look at.
 *
 * It takes the whole width between the label and the status word rather than a
 * fixed stub, because reading fifteen of these down a page is a comparison and
 * a short bar puts every answer within a few pixels of every other.
 *
 * Nothing at all for a vessel nobody can answer for -- no size on it, or
 * nothing ever put in. An empty bar would report a full jug as dry, which is
 * the one reading worth being careful about; see `percentFull`.
 *
 * Amber for low and for out, following the dot in the top bar: neither is a
 * fault, both mean fetch a bottle. Hidden from a screen reader because the
 * word beside it and the millilitres below it both say this already.
 */
function LevelBar({ vessel, state }: { vessel: Container; state: number }) {
  const full = percentFull(vessel);
  if (full === null) return null;

  return (
    <span className="h-2 min-w-8 flex-1 overflow-hidden rounded-sm bg-muted" aria-hidden>
      <span
        className={`block h-full rounded-sm ${
          state === LEVEL_OK ? "bg-primary/70" : "bg-amber-500"
        }`}
        style={{ width: `${full}%` }}
      />
    </span>
  );
}

/**
 * What the next tap is for, when the bar tags its bottles.
 *
 * Stocking the machine is a physical act with both hands full: a fresh jug goes
 * in and the tag on it goes past the reader. Picking the answer once and then
 * tapping is the whole feature, exactly as it is on the glassware page -- the
 * alternative is finding a pump in a list while holding two litres of orange
 * juice.
 *
 * Refill is the everyday one and needs no pump picked, because the same vessel
 * comes back to the same pump all night.
 */
type Mode =
  | null
  | { kind: "refill" }
  | { kind: "stand"; dispenserId: number; ingredientId: number; asFound?: boolean };

/**
 * The bottle standing on a pump: what is in it, how much, and restocking it.
 *
 * Set apart from the pump's own controls rather than run together with them,
 * because they are answers to different questions and the flat row of buttons
 * this replaced did not say which was which. *Test*, *Shot* and *Forward* work
 * the pump; *Fill it up* and *Partial fill* are about the jug on top of it,
 * and a jug can be lifted off and carried away while the pump stays where it
 * is bolted.
 *
 * Which is why what it holds is asked here too. With a vessel on the pump the
 * ingredient is a fact about *the vessel* -- it is the thing full of orange
 * juice -- and putting that control on the pump is what let somebody say pump
 * 1 held water while a jug of vodka stood on it. The dropdown on the card is
 * for the bar with no vessel to ask.
 *
 * Everything else about it -- its tag, its shape, its thresholds, what a pour
 * costs -- is a click away in `ContainerDialog`, reached from the line at the
 * top. The tag in particular: on this page a jug is identified by the pump it
 * is standing on, and 3049029380 says nothing anybody needs.
 */
function VesselBlock({
  vessel,
  ingredients,
  onOpen,
  onSetIngredient,
  onFill,
  onPartial,
  onNewBottle,
}: {
  vessel: Container;
  ingredients: Ingredient[];
  onOpen: () => void;
  onSetIngredient: (id: number) => void;
  onFill: () => void;
  onPartial: () => void;
  onNewBottle: () => void;
}) {
  const units = useUnits();
  // The shape, not the sticker, and the size in front of it: "28 oz Mason Jar"
  // is the sentence somebody would say out loud about this pump.
  const { lead } = vesselNames(vessel);
  const full = percentFull(vessel);

  return (
    <div className="space-y-2 rounded-md border border-dashed px-3 py-2">
      <button
        type="button"
        onClick={onOpen}
        className="group flex w-full cursor-pointer items-center gap-2 rounded-md text-left"
        aria-label={`Details of the ${lead} on dispenser ${vessel.dispenser_id}`}
      >
        <Cylinder
          className="h-4 w-4 shrink-0 text-muted-foreground group-hover:text-foreground"
          aria-hidden
        />
        <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground group-hover:text-foreground">
          {vessel.capacity_ml > 0 ? `${units.volume(vessel.capacity_ml)} ${lead}` : lead}
          {/* A vessel with a size but no fill has nothing to report as left,
              and "0 oz left" reads as empty rather than as unanswered -- so it
              says what it holds and stops there.

              The millilitres and not the percentage: the bar beside the pump's
              label is the percentage, and better at it than a number here. */}
          {full !== null && <> · {units.volume(vessel.remaining_ml)} left</>}
          {" · "}
          {filledAgo(vessel.filled_at)}
        </span>
      </button>

      {/* One line: what is in it, and the three ways of saying it has been
          restocked. The dropdown had the card's full width and used a third of
          it -- an ingredient name is two or three words -- so the buttons sat
          under a band of nothing. It takes what it needs and the rest of the
          row is used.

          Why three. Full is the everyday one and asks nothing. Partial is for
          the time there was only two litres of juice for a four-litre jug, and
          it exists because both of the alternatives misreport: saying it is
          full records two litres that are not there, and saying nothing leaves
          the count near zero, so the pump drops its ingredient off the menu
          with two litres standing on the machine. New bottle is the one that
          went on at a different price. */}
      <div className="flex flex-wrap items-center gap-2">
        <Thumb
          item={
            ingredients.find((b) => b.id === vessel.ingredient_id) ?? {
              name: vessel.ingredient_name || "?",
              image_light: "",
              image_dark: "",
            }
          }
          size={36}
        />
        {/* Wrapped rather than given the flex classes itself: a className on
            it replaces the field styling instead of adding to it. */}
        <div className="min-w-[10rem] flex-1 basis-40">
          <IngredientSelect
            list={ingredients}
            value={vessel.ingredient_id}
            onChange={onSetIngredient}
            aria-label={`What the vessel on dispenser ${vessel.dispenser_id} holds`}
          />
        </div>
        <Button size="sm" variant="secondary" title="Filled to the top" onClick={onFill}>
          Fill it up
        </Button>
        <Button size="sm" variant="ghost" title="Say how much went in" onClick={onPartial}>
          Partial fill
        </Button>
        <Button
          size="sm"
          variant="ghost"
          title="A bottle at a different price went on"
          onClick={onNewBottle}
        >
          New bottle
        </Button>
      </div>
    </div>
  );
}

export default function DispensersPage() {
  const { options: display } = useDisplayOptions();
  const units = useUnits();
  // Which pump's bottle is being priced, if any. Here rather than on the
  // ingredient editor alone because this is the page somebody is looking at
  // with the empty bottle in their hand.
  //
  // The pump rather than the ingredient, because two pumps can hold the same
  // thing in two vessels bought at two prices -- which is the case the
  // per-vessel price exists for.
  const [pricing, setPricing] = useState<number | null>(null);
  //: Which pump's vessel is being part filled, if any. Its own state rather
  //: than a mode of the one above: the two buttons mean different things and
  //: only one of them asks a question.
  const [partial, setPartial] = useState<number | null>(null);
  //: Which pump's vessel is being looked at in full, by pump rather than by
  //: vessel: a read-back that replaces the vessel keeps the dialog on the
  //: fresh copy, and one that takes it off the pump closes the dialog by
  //: leaving nothing to show.
  const [details, setDetails] = useState<number | null>(null);
  const [dispensers, setDispensers] = useState<DispenserInfo[]>([]);
  //: Which pumps are open, by id. A set rather than one id, because two
  //: bottles get swapped together often enough that closing the first to open
  //: the second would be the thing to complain about.
  //:
  //: Held here rather than in each card so that a live refresh -- which
  //: replaces every row -- does not fold a card back up under the person
  //: working in it.
  const [open, setOpen] = useState<Set<number>>(new Set());
  //: The vessels that are off a pump and still hold something. Empty on every
  //: bar that has never taken one off, which is why the card hides itself.
  const [putDown, setPutDown] = useState<Container[]>([]);
  const [ingredientList, setIngredientList] = useState<Ingredient[]>([]);
  //: The shapes a vessel can be, for the dropdown on each pump carrying one.
  const [shapes, setShapes] = useState<GlassType[]>([]);
  const [loading, setLoading] = useState(true);
  // Counted, not a flag: two rows changed in quick succession each have a
  // request in flight, and the first to land must not clear the notice.
  const [inFlight, setInFlight] = useState(0);
  const [savedAt, setSavedAt] = useState(0);
  const [mode, setMode] = useState<Mode>(null);
  //: How many bottles this run of tapping has got through, so somebody
  //: restocking can see it is working without reading the list.
  const [tally, setTally] = useState(0);
  // Read inside the scan handler, which is set up once and would otherwise
  // close over whichever mode was showing when the page loaded.
  const running = useRef<Mode>(null);
  // The same switch the glassware page reads. A vessel on a pump is a glass
  // with a tube in it -- one table, one switch. There was a second one for
  // bottles, from when they were a table of their own.
  const tagsOnBottles = Boolean(display.nfc_enabled && display.nfc_glasses);
  //: Whether this bar offers Forward, Reverse and Stop on each pump.
  const handRun = Boolean(display.manual_pump_control);

  const load = useCallback(() => {
    Promise.all([fetchDispensers(), fetchIngredients()])
      .then(([d, b]) => {
        setDispensers(d);
        setIngredientList(reparentOrphans(b));
      })
      .catch((err) => toast.error(err.message))
      .finally(() => setLoading(false));
    // The vessels on the pumps need no request: every one arrives with its
    // pump. The ones *beside* them do -- a jug taken off pump 3 still holds
    // two litres of juice, and it is on no pump to arrive with.
    //
    // Quietly, like the shapes below: the usual answer is none, and a bar that
    // has never taken a jug off should not be told about a list it never uses.
    listContainers("shelf")
      .then(setPutDown)
      .catch(() => undefined);
    fetchGlassTypes()
      .then(setShapes)
      .catch(() => undefined);
  }, []);

  useEffect(load, [load]);

  // Every pour comes off these, and the pour is happening on the tablet at
  // the bar. Held while a price, a part fill or a vessel's thresholds are
  // being typed.
  useLiveRefresh(load, pricing === null && partial === null && details === null);

  const toggle = (id: number) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  /** The one place the mode moves, so the ref and the tally move with it. */
  const pick = (next: Mode) => {
    running.current = next;
    setMode(next);
    setTally(0);
  };

  // A bottle held against the reader, once somebody has said what the tap is
  // for. Nothing picked means nothing happens: this page is open all evening,
  // and a tap nobody asked for should not restock a pump.
  useEffect(() => {
    if (!tagsOnBottles) return;
    return watchScans(async (uid) => {
      const now = running.current;
      if (!now) return;
      try {
        const result = await scanContainer(
          uid,
          now.kind === "stand" ? now.dispenserId : 0,
          now.kind === "stand" ? now.ingredientId : 0,
          now.kind === "stand" && Boolean(now.asFound)
        );
        const vessel = result.container;
        toast.success(
          now.kind !== "stand"
            ? `${vessel?.ingredient_name || "That bottle"} is full again`
            : now.asFound
              ? `${vessel?.ingredient_name || "That bottle"} is back on dispenser ${
                  now.dispenserId
                }, still holding what was in it`
              : `${vessel?.ingredient_name || "That bottle"} is on dispenser ${now.dispenserId}`
        );
        setTally((n) => n + 1);
        load();
      } catch (err) {
        toast.error((err as Error).message);
      }
    });
  }, [load, tagsOnBottles]);

  /**
   * Say what is on a dispenser, and write it straight away.
   *
   * Stocking the machine is a physical act: you plug a bottle in, then say so
   * here. A save button leaves the screen disagreeing with the hardware until
   * someone remembers to press it, and what it would guard against does not
   * apply -- one pump is named in the path, so saying what is on it cannot
   * disturb another.
   *
   * One click, an ingredient, and nothing else: this is the whole of stocking
   * a machine that tags nothing and counts nothing, and it is deliberately
   * still one click. What it writes underneath is a vessel rather than a field
   * on the pump -- see `loadDispenser` -- which is what stops a pump being
   * told it holds water while a jug of vodka stands on it. A bar that does not
   * care never learns the difference.
   */
  const assign = useCallback(
    async (dispenserId: number, ingredientId: number) => {
      const previous = dispensers.find((d) => d.id === dispenserId);
      if (!previous || previous.ingredient_id === ingredientId) return;

      const name = ingredientList.find((b) => b.id === ingredientId)?.name || "";
      const put = (row: DispenserInfo) =>
        setDispensers((prev) => prev.map((d) => (d.id === dispenserId ? row : d)));

      put({ ...previous, ingredient_id: ingredientId, ingredient_name: name });
      setInFlight((n) => n + 1);

      try {
        await loadDispenser(dispenserId, { ingredient_id: ingredientId });
        setSavedAt(Date.now());
        // The machine re-reads its levels when a dispenser changes hands, so
        // the reading shown here is stale the moment it is reassigned.
        setDispensers(await fetchDispensers());
      } catch (err) {
        // Only this row goes back: another row's change may have landed while
        // this one was still in the air.
        put(previous);
        toast.error((err as Error).message);
      } finally {
        setInFlight((n) => n - 1);
      }
    },
    [dispensers, ingredientList]
  );

  // These all reject with the reason now. They used to answer with a body that
  // was empty on success and carried the complaint on failure, which meant
  // reading the body to find out -- and /ws/reset, which answered "ok", was
  // read as a failure whose message was the word "ok".
  /**
   * Do something to the machine, say so, and read back what it did.
   *
   * The read-back is the point. Every action behind this button row changes
   * something this page is *showing* -- a test dispense and a shot both come
   * off the count on the card above them -- and without it the screen goes on
   * claiming the old number until somebody reloads. A toast saying it worked
   * over a figure that has not moved reads as a machine that has stopped
   * working, which is worse than no toast at all.
   *
   * After, not before: the row that comes back should be the one the action
   * produced.
   */
  const handleAction = async (label: string, action: () => Promise<unknown>) => {
    try {
      await action();
      toast.success(label);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      // Whatever happened. A failure half way through is exactly when the
      // screen and the machine are most likely to disagree.
      load();
    }
  };

  // dispenser id -> the *other* dispensers holding the same thing.
  //
  // Keyed by the pump and not by what is in it. Keyed by the ingredient, two
  // pumps of the same gin each wrote their answer to the one entry and the
  // second overwrote the first -- so both cards read whichever was computed
  // last, and one of them announced "Also in dispenser 2" on dispenser 2.
  const duplicates = new Map<number, number[]>();
  for (const d of dispensers) {
    if (!d.ingredient_id) continue;
    const others = dispensers
      .filter((o) => o.id !== d.id && o.ingredient_id === d.ingredient_id)
      .map((o) => o.id)
      .sort((a, b) => a - b);
    if (others.length > 0) duplicates.set(d.id, others);
  }

  if (loading) {
    return <Waiting />;
  }

  return (
    <PageShell title="Dispensers" wide>
      {/* Pick the answer once, then tap. Restocking is done with both hands
          full, and the alternative is finding a pump in a list while holding
          a two-litre jug. */}
      {tagsOnBottles && (
        <Card>
          {/* The question and its two plainest answers on one line. They were
              stacked, which cost a row of the page to a heading with three
              words under it -- and this page is fifteen cards long, so a row
              spent here is a pump that did not fit on the screen. */}
          <CardHeader className="pb-2">
            <CardTitle className="flex flex-wrap items-center gap-x-3 gap-y-2 text-lg">
              <span>What is the next tap for?</span>
              <span className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant={mode === null ? "default" : "secondary"}
                  onClick={() => pick(null)}
                >
                  Nothing
                </Button>
                <Button
                  size="sm"
                  variant={mode?.kind === "refill" ? "default" : "secondary"}
                  onClick={() => pick({ kind: "refill" })}
                >
                  Filled up
                </Button>
              </span>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-muted-foreground">Put on</span>
              {dispensers.map((d) => (
                <Button
                  key={d.id}
                  size="sm"
                  variant={
                    mode?.kind === "stand" && mode.dispenserId === d.id && !mode.asFound
                      ? "default"
                      : "secondary"
                  }
                  onClick={() =>
                    pick({ kind: "stand", dispenserId: d.id, ingredientId: d.ingredient_id })
                  }
                >
                  {d.id}
                </Button>
              ))}
            </div>

            {/* The same row again, meaning "and it is not full".

                Its own row rather than a switch beside the one above, because
                the two are picked at different moments by somebody holding
                different things: a fresh bottle goes on the pump full, and
                this is the jug that came off half an hour ago. A switch would
                also be a setting that stays where it was left, and the wrong
                answer here silently reports two litres that are not there.

                Only offered once something is on the shelf, because until
                then there is nothing it could mean. */}
            {putDown.length > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs text-muted-foreground">Put back as it was</span>
                {dispensers.map((d) => (
                  <Button
                    key={d.id}
                    size="sm"
                    variant={
                      mode?.kind === "stand" && mode.dispenserId === d.id && mode.asFound
                        ? "default"
                        : "secondary"
                    }
                    onClick={() =>
                      pick({
                        kind: "stand",
                        dispenserId: d.id,
                        ingredientId: d.ingredient_id,
                        asFound: true,
                      })
                    }
                  >
                    {d.id}
                  </Button>
                ))}
              </div>
            )}

            {/* A pump nobody has stocked has nothing for the vessel to
                inherit, and the machine refuses the tap rather than recording
                a jug of nothing. Asked here rather than as an error after the
                tap: somebody is standing at the pump with the jug in their
                hand, and the answer is the same for the whole crate. */}
            {mode?.kind === "stand" && !mode.ingredientId && (
              <div className="space-y-1">
                <p className="text-xs text-muted-foreground">
                  Pump {mode.dispenserId} holds nothing yet. What is going on it?
                </p>
                <IngredientSelect
                  list={ingredientList}
                  value={mode.ingredientId}
                  onChange={(id) => pick({ ...mode, ingredientId: id })}
                  aria-label={`What is going on dispenser ${mode.dispenserId}`}
                />
              </div>
            )}

            <p className="text-sm">
              {mode?.kind === "stand" && !mode.ingredientId ? (
                <span className="text-muted-foreground">
                  Pick that first. A pump that holds nothing pours nothing, so a tap now would only
                  be refused.
                </span>
              ) : mode ? (
                <>
                  <span className="font-medium">{tally}</span> tapped. Keep going, or pick something
                  else above.
                </>
              ) : (
                <span className="text-muted-foreground">
                  A bottle tapped onto a pump takes over that pump and counts as full. One the
                  machine has not seen becomes a bottle as it goes.
                </span>
              )}
            </p>
          </CardContent>
        </Card>
      )}

      {/* Cleaning, resetting and re-reading the levels used to be a row
          across the top of this page. This is the page somebody works during a
          party -- a bottle runs out, they swap it and tap it in -- and the
          first button on it started every pump emptying itself into whatever
          was underneath. They live under Settings -> Maintenance now. */}

      {/* A row per pump, closed, and fifteen of them on one screen.

          Every card used to be open: a picture, a dropdown, a vessel line and
          seven buttons, about 180px each, so a fifteen-pump machine was six
          screens of scrolling. What somebody reads down this page for is which
          one needs a hand -- a question the top line answers on its own -- and
          everything under it is for the one pump they then deal with. */}
      <div className="space-y-2">
        {dispensers.map((d) => (
          <Card
            key={d.id}
            size="sm"
            className={d.connected === false ? "border-destructive/50" : undefined}
          >
            <Collapsible open={open.has(d.id)} onOpenChange={() => toggle(d.id)}>
              <CardHeader className="pb-0">
                {/* Everything the scan down the page asks: which pump, what is
                    in it, how full, and whether it is all right. The
                    ingredient is here as well as in the block below because
                    this is the line that gets read; the bar moves right of it
                    so the two do not fight for the same column.

                    `render`/`nativeButton` because a button may not contain
                    the chevron's own semantics -- see DrinkCard, same
                    reasoning. */}
                <CollapsibleTrigger
                  render={<div />}
                  nativeButton={false}
                  className="flex w-full cursor-pointer items-center gap-3 text-left"
                  aria-label={`Dispenser ${d.id}, ${d.ingredient_name || "nothing loaded"}`}
                >
                  <CardTitle className="shrink-0 text-base">Dispenser {d.id}</CardTitle>
                  <span className="min-w-0 max-w-[40%] shrink truncate text-sm text-muted-foreground">
                    {d.ingredient_name || "nothing loaded"}
                  </span>
                  {d.container && <LevelBar vessel={d.container} state={d.level_state} />}
                  {/* The whole of what the dashed paragraph under here used to
                      say. It was three lines of red-bordered prose on a card
                      that is otherwise one line, repeated for every unplugged
                      position -- and it is advice for the one moment somebody
                      is looking into it, not a standing fact about the bar. */}
                  <span
                    className="ml-auto shrink-0 text-sm text-muted-foreground"
                    title={
                      d.connected === false
                        ? "Nothing answers here, so nothing loaded on it can pour. Check the cable, then restart from Settings."
                        : undefined
                    }
                  >
                    {d.connected === false
                      ? "No pump"
                      : (STATUS_LABELS[d.level_state] ?? "Unknown")}
                  </span>
                  <ChevronDown
                    className={`h-4 w-4 shrink-0 text-muted-foreground transition-transform ${
                      open.has(d.id) ? "rotate-180" : ""
                    }`}
                    aria-hidden
                  />
                </CollapsibleTrigger>
              </CardHeader>
              <CollapsibleContent>
                <CardContent className="space-y-3 pt-3">
                  {/* What is loaded, which is the whole question this page answers
                  when you are stocking the machine -- asked in one of two
                  places, and never in both.

                  With a vessel on the pump it is asked of the vessel, in the
                  block below: the jug is the thing full of orange juice, and a
                  pump that could be told otherwise is how one came to be
                  labelled water while it was still full of vodka.

                  Without one, it is asked here, and this is the whole of
                  stocking a machine that tags nothing and counts nothing. One
                  dropdown, one click. What it writes underneath is a vessel
                  all the same -- see `loadDispenser` -- but nothing on this
                  card mentions it, because nobody has said anything about it
                  yet. See `isDescribed`. */}
                  <div className="space-y-2">
                    {!(d.container && isDescribed(d.container)) && (
                      <div className="flex flex-wrap items-center gap-2">
                        <Thumb
                          item={
                            ingredientList.find((b) => b.id === d.ingredient_id) ?? {
                              name: d.ingredient_name || "?",
                              image_light: "",
                              image_dark: "",
                            }
                          }
                          size={36}
                        />
                        {/* Wrapped rather than given the flex classes itself: a
                        className on it replaces the field styling instead of
                        adding to it. Sized to what an ingredient name needs
                        rather than to the card, for the reason the vessel
                        block's row gives: the rest of the line is then usable
                        instead of being a band of nothing. */}
                        <div className="min-w-[10rem] flex-1 basis-40">
                          <IngredientSelect
                            list={ingredientList}
                            value={d.ingredient_id}
                            onChange={(id) => assign(d.id, id)}
                            aria-label={`Ingredient in dispenser ${d.id}`}
                          />
                        </div>
                        {/* Pricing a bottle where there is no vessel to fill.
                            With one on the pump this sits in the block
                            instead, beside the other two ways a bottle gets
                            restocked; without one there is no level to count
                            and no block to put it in, so the press means the
                            other thing worth recording at this machine --
                            what a bottle of this costs.

                            That is the catalogue, so it opens the catalogue
                            editor rather than making somebody find it two
                            pages away. It is also the upgrade path: it sets a
                            size and fills, which is what turns the invisible
                            vessel underneath into one the card will draw. */}
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={!d.ingredient_id}
                          title={
                            d.ingredient_id
                              ? "Record what this bottle cost, for drinks poured from here on"
                              : "Nothing loaded in this dispenser"
                          }
                          onClick={() => setPricing(d.id)}
                        >
                          New bottle
                        </Button>
                      </div>
                    )}
                    {d.container && isDescribed(d.container) && (
                      <VesselBlock
                        vessel={d.container}
                        ingredients={ingredientList}
                        onOpen={() => setDetails(d.id)}
                        // Said of the vessel, and the pump follows. Through the
                        // container rather than the pump because the pump will
                        // refuse to be told anything about a tagged jug -- which
                        // is the rule this whole arrangement rests on.
                        onSetIngredient={(id) =>
                          handleAction("What it holds", () =>
                            saveContainer(d.container!.id, { ingredient_id: id })
                          )
                        }
                        onFill={() =>
                          handleAction(
                            `${d.ingredient_name || "That vessel"} is full`,
                            async () => {
                              // No body: an empty fill means to the top, which is
                              // the only thing this button has ever meant.
                              const filled = await refillContainer(d.container!.id);
                              // Out of the answer rather than out of a second
                              // request. The row that comes back *is* the new one,
                              // so the card is right before any refetch lands and
                              // right even if one never does.
                              setDispensers((prev) =>
                                prev.map((row) =>
                                  row.id === d.id ? { ...row, container: filled } : row
                                )
                              );
                              load();
                            }
                          )
                        }
                        onPartial={() => setPartial(d.id)}
                        onNewBottle={() => setPricing(d.id)}
                      />
                    )}
                    {/* Not a fault, but worth saying: a drink pours the amount it
                    asked for from one of them, not that amount from each.
                    Indented to the text column above rather than the card, so
                    it reads as another line about this pump. */}
                    {duplicates.has(d.id) && (
                      <p className="text-xs text-muted-foreground">
                        Also in dispenser {duplicates.get(d.id)!.join(" and ")}. Drinks pour from
                        whichever is emptier, so one runs dry and can be swapped while the other
                        keeps going.
                      </p>
                    )}
                  </div>
                  <div className="flex gap-2 flex-wrap">
                    {/* Which of fifteen identical pumps is this one. Asked and
                    answered in the same moment, which is why it replaced the
                    colours: nothing to remember, and nothing to go stale when
                    a bottle moves to another pump. */}
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={async () => {
                        // Not handleAction: the answer carries how long the rest
                        // stay dark, and a screen that does not say so leaves
                        // somebody wondering whether they have broken the bar.
                        try {
                          const { seconds } = await pointAtDispenser(d.id);
                          toast.success(
                            `Dispenser ${d.id} is lit — the rest go dark for ${seconds} seconds`
                          );
                        } catch (err) {
                          toast.error((err as Error).message);
                        }
                      }}
                    >
                      <Lightbulb className="mr-1.5 h-3.5 w-3.5" />
                      Show me this one
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => handleAction("Test done", () => dispenserTest(d.id))}
                    >
                      Test
                    </Button>
                    {/* Pours one standard measure of whatever is loaded here. The
                    amount is the Standard pour setting on the Menu page. */}
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={!d.ingredient_id}
                      title={
                        d.ingredient_id
                          ? `Pour ${units.volume(display.shot_size)} of ${d.ingredient_name}`
                          : "Nothing loaded in this dispenser"
                      }
                      onClick={() =>
                        handleAction(`Poured ${units.volume(display.shot_size)}`, () =>
                          pourShot(d.ingredient_id)
                        )
                      }
                    >
                      Shot
                    </Button>
                    {/* Behind a switch, off by default. These run a pump for as
                    long as somebody holds the button, which is the one pour on
                    this page that nobody counts -- the machine cannot know how
                    long it was held, so a bottle emptied this way leaves a
                    count saying it is full. Everything needed during service
                    is measured: a shot, a test, a fill.

                    Whether that matters is a fact about the bar rather than
                    about the person, which is why it is a setting and not a
                    role. The server refuses them with the switch off too; a
                    button nobody can see is not a permission. */}
                    {handRun && (
                      <>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => handleAction("Running forward", () => dispenserOn(d.id))}
                        >
                          Forward
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() =>
                            handleAction("Running reverse", () => dispenserReverse(d.id))
                          }
                        >
                          Reverse
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => handleAction("Stopped", () => dispenserOff(d.id))}
                        >
                          Stop
                        </Button>
                      </>
                    )}
                  </div>
                </CardContent>
              </CollapsibleContent>
            </Collapsible>
          </Card>
        ))}
      </div>

      {/* What is off the pumps and still holding something.

          Hidden until there is one, which on most bars is never: a machine
          that does not tag its bottles has nothing that can be put down and
          found again, and should not be told about a shelf it cannot use.

          Here rather than on the glassware page, which is where these used to
          land. A four-litre jug of orange juice listed among the tumblers is
          filed by what it is made of rather than by what it is for, and the
          one question worth asking about it -- how much is left -- is not
          asked on that page. */}
      {putDown.length > 0 && (
        <Card className="mt-4">
          <CardHeader>
            <CardTitle className="text-base">On the shelf</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {putDown.map((vessel) => {
              const { lead, trail } = vesselNames(vessel);
              return (
                <div key={vessel.id} className="flex items-center gap-3 text-sm">
                  <Cylinder className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
                  <span className="min-w-0 flex-1 truncate">
                    {vessel.ingredient_name || "Something"}
                    <span className="ml-2 text-xs text-muted-foreground">
                      {vessel.capacity_ml > 0
                        ? `${units.volume(vessel.capacity_ml)} ${lead}`
                        : lead}
                      {trail && ` · ${trail}`}
                      {percentFull(vessel) !== null && (
                        <> · {units.volume(vessel.remaining_ml)} left</>
                      )}
                    </span>
                  </span>
                </div>
              );
            })}
            {/* Said once for the card rather than on every row. Putting one
                back is a tap, and the row of pump numbers above is where that
                is aimed -- so this points at it instead of repeating it. */}
            <p className="pt-1 text-xs text-muted-foreground">
              {tagsOnBottles
                ? "Tap one onto a pump with Put back as it was, above, to keep what is in it."
                : "Turn tags on to put one back without declaring it full."}
            </p>
          </CardContent>
        </Card>
      )}

      {dispensers.length > 0 && <SaveStatus saving={inFlight > 0} savedAt={savedAt} />}

      {dispensers.length === 0 && (
        <p className="text-center text-muted-foreground pt-4">
          No dispensers found. Make sure the backend is running.
        </p>
      )}

      {partial !== null &&
        (() => {
          const pump = dispensers.find((d) => d.id === partial);
          if (!pump?.container) return null;
          return (
            <PartialFillDialog
              vessel={pump.container}
              ingredient={ingredientList.find((b) => b.id === pump.ingredient_id)}
              onClose={() => setPartial(null)}
              onFilled={load}
            />
          );
        })()}

      {details !== null &&
        (() => {
          const pump = dispensers.find((d) => d.id === details);
          if (!pump?.container) return null;
          const id = pump.container.id;
          return (
            <ContainerDialog
              vessel={pump.container}
              shapes={shapes}
              onClose={() => setDetails(null)}
              onShapesChanged={() =>
                fetchGlassTypes()
                  .then(setShapes)
                  .catch(() => undefined)
              }
              // Through handleAction, so the page reads itself back: what the
              // machine does with these figures shows in the word at the top
              // of the card, and the dialog is handed the stored answer.
              onSetShape={(typeId) =>
                handleAction("Shape set", () => saveContainer(id, { type_id: typeId }))
              }
              onSetLevels={(levels) =>
                handleAction("Warnings set", () => saveContainer(id, levels))
              }
              ingredients={ingredientList}
              // The pump follows the jug, which is the direction that is safe:
              // the thing being repurposed is the thing somebody is looking at.
              onSetIngredient={(ingredientId) =>
                handleAction("What it holds", () =>
                  saveContainer(id, { ingredient_id: ingredientId })
                )
              }
              // Closed here rather than left to unmount itself when the pump
              // comes back empty, because `details` outliving the dialog would
              // hold the live refresh off for the rest of the evening.
              onTakeOff={() =>
                handleAction("On the shelf, still holding what was in it", () =>
                  unloadDispenser(pump.id)
                ).then(() => setDetails(null))
              }
              onRetire={() =>
                handleAction("Out of use. Its tag is free again.", () => retireContainer(id)).then(
                  () => setDetails(null)
                )
              }
            />
          );
        })()}

      {pricing !== null &&
        (() => {
          const pump = dispensers.find((d) => d.id === pricing);
          const ingredient = ingredientList.find((b) => b.id === pump?.ingredient_id);
          return ingredient ? (
            <BottleDialog
              ingredient={ingredient}
              container={pump?.container}
              onClose={() => setPricing(null)}
              onSaved={load}
            />
          ) : null;
        })()}
    </PageShell>
  );
}
