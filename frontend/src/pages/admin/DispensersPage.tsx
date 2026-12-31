import { AdvisorHint } from "@/components/AdvisorHint";
import { useState, useEffect, useCallback, useRef } from "react";
import {
  DndContext,
  DragOverlay,
  useDraggable,
  useDroppable,
  useSensors,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { usePressSensor } from "@/hooks/usePressSensor";
import { toast } from "sonner";
import type { Vessel, DispenserInfo, VesselType, Ingredient } from "@/types";
import {
  fetchDispensers,
  fetchGlassTypes,
  fetchIngredients,
  refillContainer,
  retireContainer,
  saveContainer,
  scanContainer,
  scanTag,
  watchScans,
  loadDispenser,
  unloadDispenser,
  listVessels,
  loadBottle,
  pointAtDispenser,
  dispenserOn,
  dispenserReverse,
  dispenserOff,
  dispenserTest,
  pourShot,
} from "@/api";
import { BottleWine, ChevronDown, GripVertical, Lightbulb, Trash2 } from "lucide-react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Button } from "@/components/ui/button";
import Thumb from "@/components/Thumb";
import { SaveStatus } from "@/components/OptionRows";
import IngredientSelect from "@/components/IngredientSelect";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useUnits } from "@/hooks/useUnits";
import BottleDialog from "@/components/BottleDialog";
import NewBottleDialog from "@/components/NewBottleDialog";
import PartialFillDialog from "@/components/PartialFillDialog";
import VesselDialog from "@/components/VesselDialog";
import { reparentOrphans } from "@/lib/ingredientTree";
import { filledAgo, isDescribed, percentFull, vesselNames } from "@/lib/vessels";
import { LEVEL_OK, moved, pumpIdLabel, standing } from "@/lib/dispensers";
import { shelfGroups } from "@/lib/shelf";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

const STATUS_LABELS: Record<number, string> = {
  0: "Out",
  1: "OK",
  2: "Low",
};

/**
 * How full the vessel on this pump is, as something to glance at.
 *
 * Beside the pump's own label, because that is what somebody restocking reads
 * down: fifteen cards, and the question is which of them needs a hand. The
 * figures underneath say how much and where the warnings sit; this says which
 * row to look at.
 *
 * Narrow on a phone, where the row has 341px for a pump number, a bottle, a
 * bar and a word, and the bottle was losing -- "Vo…" is not a thing it says.
 * A bar is a comparison and fifteen rows do not fit on that screen to be
 * compared; the word beside it is the answer either way.
 *
 * A set width rather than whatever is left over between the label and the
 * status word. Reading fifteen of these down a page is a comparison, and a
 * short bar puts every answer within a few pixels of every other -- but it
 * took *all* of the slack, which on a wide screen came out as 900px of bar
 * for a figure that needs a tenth of it, and which is most of why the page
 * had to be that wide at all. At 6rem a percent is near enough a pixel, which
 * tells a fifth from a quarter at a glance, and the slack goes to the name of
 * the bottle instead.
 *
 * Nothing at all for a vessel nobody can answer for -- no size on it, or
 * nothing ever put in. An empty bar would report a full jug as dry, which is
 * the one reading worth being careful about; see `percentFull`.
 *
 * Amber for low and for out, following the dot in the top bar: neither is a
 * fault, both mean fetch a bottle. Hidden from a screen reader because the
 * word beside it and the millilitres below it both say this already.
 */
function LevelBar({ vessel, state }: { vessel: Vessel; state: number }) {
  const full = percentFull(vessel);
  if (full === null) return null;

  return (
    // The track is `bg-background` rather than `bg-muted` because the bar now
    // sits inside the badge, and `bg-muted` on `bg-muted/40` is two greys a
    // shade apart -- an empty bottle read as no bar at all.
    <span
      className="h-2 w-12 shrink-0 overflow-hidden rounded-sm bg-background/70 sm:w-24"
      aria-hidden
    >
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
 * A pump whose bottle nobody has measured, and the one place this software
 * introduces itself.
 *
 * Everything a bottle would have to be measured to say hides until somebody
 * measures one -- no bar, no millilitres, no fill buttons. What does not hide
 * any more is the bottle itself: it is drawn on every loaded pump, because a
 * row naming an ingredient with no bottle near it is the old model drawn over
 * the new one. That rule is still right about the figures and it has one hole
 * in it: a bar that never sees any of this has no way to find out it exists.
 * Reading the release notes is not a plan.
 *
 * So one glyph, on the row they are already reading, where the level bar would
 * be if there were a level to draw. It is deliberately not a button: it sits
 * inside the card's own trigger, and a control nested in a control is the kind
 * of thing that works until somebody uses a keyboard. Opening the card is the
 * next step and the card is what the whole row already does.
 *
 * `Level` decides when it is drawn at all: an empty pump is not unlimited, it
 * is empty, and the word for that is already beside the pump's number.
 */
function Unlimited() {
  return (
    <span
      className="shrink-0 text-base leading-none text-muted-foreground"
      title="Unlimited — this pump pours until you say otherwise. Add a bottle with a size to track what is left and what it cost."
      aria-label="Unlimited: nobody has said how big this bottle is"
    >
      ∞
    </span>
  );
}

/**
 * How much is left, whichever way this bottle can say it.
 *
 * It belongs beside the name rather than out in the row: how full a bottle is
 * is a fact about the bottle, and it was sitting in the middle of the card
 * between the bottle and the pump's own status -- close enough to the word
 * "Low" to read as if the two were one reading about the machine.
 *
 * Nothing at all for a pump with no bottle on it. `LevelBar` already declines
 * a vessel it cannot answer for; the ∞ declines a pump that does not answer,
 * because "Unlimited" beside "No pump" is two claims about one row and only
 * one of them is worth reading.
 */
function Level({ d }: { d: DispenserInfo }) {
  if (!d.vessel) return null;
  if (d.vessel.capacity_ml) return <LevelBar vessel={d.vessel} state={d.level_state} />;
  if (d.ingredient_id > 0 && d.connected !== false) return <Unlimited />;
  return null;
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
  | { kind: "inspect" }
  | { kind: "refill" }
  | { kind: "stand"; dispenserId: number; ingredientId: number; asFound?: boolean };

/**
 * Somewhere a bottle can be dropped: a pump, or the shelf.
 *
 * A wrapper rather than the hook called in the card itself, because the cards
 * are drawn in a `.map` and a hook cannot be. Nothing else about the card has
 * to know it is a target.
 */
function DropZone({
  id,
  disabled,
  className,
  children,
}: {
  id: string;
  disabled?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  const { setNodeRef, isOver } = useDroppable({ id, disabled });
  return (
    <div
      ref={setNodeRef}
      className={`${className ?? ""} rounded-xl transition-shadow ${
        isOver && !disabled ? "ring-2 ring-primary" : ""
      }`}
    >
      {children}
    </div>
  );
}

/**
 * A bottle you can pick up and put somewhere else.
 *
 * Only tagged ones. An untagged bottle is anonymous -- its identity is the
 * pump it stands on -- so dragging it off would not move it anywhere, it
 * would throw it away, and a drag is much too easy a thing to do by accident
 * for that to be what it means.
 *
 * `listeners` go on a handle inside rather than on this wrapper, so the
 * dropdown and the buttons in a vessel block stay usable: a pointer-down
 * anywhere in the block would otherwise start a drag instead of opening the
 * select.
 */
function DragHandle({ id, label }: { id: string; label: string }) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({ id });
  return (
    <button
      ref={setNodeRef}
      type="button"
      className={`cursor-grab touch-none rounded p-1 text-muted-foreground hover:text-foreground ${
        isDragging ? "opacity-40" : ""
      }`}
      aria-label={label}
      {...listeners}
      {...attributes}
    >
      <GripVertical className="h-4 w-4" aria-hidden />
    </button>
  );
}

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
  d,
  vessel,
  ingredients,
  onOpen,
  onSetIngredient,
  onFill,
  onPartial,
  onDescribe,
}: {
  /** The pump it is standing on, for the reading and whether one answers. */
  d: DispenserInfo;
  /** `d.vessel`, narrowed by the caller. */
  vessel: Vessel;
  ingredients: Ingredient[];
  onOpen: () => void;
  onSetIngredient: (id: number) => void;
  onFill: () => void;
  onPartial: () => void;
  /** Give it a size, a price and a fill -- the one act that describes one. */
  onDescribe: () => void;
}) {
  const units = useUnits();
  // The shape, not the sticker, and the size in front of it: "28 oz Mason Jar"
  // is the sentence somebody would say out loud about this pump.
  const { lead } = vesselNames(vessel);
  const full = percentFull(vessel);
  // Whether anybody has said anything about this bottle: a size, a shape or a
  // tag. The panel is drawn either way and the *shape* of it does not change,
  // which is the point -- describing a bottle should fill a card in, not
  // replace it with a different one.
  const described = isDescribed(vessel);

  return (
    // Solid and filled, not a dashed outline. Dashes read as a placeholder --
    // a slot waiting for something, which is what the shelf's empty state is
    // -- and this is the opposite: the one thing on the card somebody can put
    // their hands on and carry away.
    // A panel with a name on it, rather than two rows that happen to share a
    // background. The bottle's own line is a header with a rule under it and
    // the things you do to the bottle sit beneath -- so it reads as one object
    // with parts, which is what it is. It was a strip, and a strip on a card
    // reads as more card.
    //
    // `overflow-hidden` so the header's rule stops at the rounded corner
    // rather than running out past it.
    <div className="overflow-hidden rounded-md border bg-muted/40">
      {/* The grip and the level bar, which belong to whichever drawing of this
          bottle is on screen. Open, that is this panel; shut, it is the badge
          on the row above, and the badge is not drawn while this is -- see
          `badgeShown`. One bottle, one handle: dnd-kit keys a draggable by its
          id, so two of them claiming `vessel-7` is not two ways to pick the
          same bottle up, it is a collision. */}
      <div className="flex items-center gap-2 border-b bg-background/30 px-3 py-1.5">
        <DragHandle
          id={`vessel-${vessel.id}`}
          label={`Move ${vessel.ingredient_name || "this bottle"} off dispenser ${vessel.dispenser_id}`}
        />
        <button
          type="button"
          // A bottle nobody has described leads to the one dialog that can
          // describe one. Not to `VesselDialog`, which would let somebody set
          // a size without a fill -- and a size with no fill reads as empty,
          // which takes the pump off the menu. See `_lend_a_size`: a size and
          // a fill are one act or neither.
          onClick={described ? onOpen : onDescribe}
          className="group flex min-w-0 flex-1 cursor-pointer items-center gap-2 rounded-md text-left"
          aria-label={
            described
              ? `Details of the ${lead} on dispenser ${vessel.dispenser_id}`
              : `Say how big the bottle on dispenser ${vessel.dispenser_id} is`
          }
        >
          {/* A bottle rather than a cylinder. Both are true of a vessel on a
              pump and only one of them is what somebody would draw: a cylinder
              is the shape of a jug seen by a geometer, and every other word on
              this page says "bottle". */}
          <BottleWine className="h-4 w-4 shrink-0 text-foreground/70" aria-hidden />
          {/* The vessel's own name carries the block, at the weight of a
              heading rather than of a footnote. It was one grey line of the
              same size as everything under it -- which said the jug was an
              annotation on the pump, when the whole of this change is that it
              is the thing the pump is an attachment to.

              Its figures stay small beside it. How much is left and when it
              was filled are facts *about* the jug, and reading them at the
              same weight as its name was most of why none of it stood out. */}
          <span className="min-w-0 flex-1 truncate">
            {/* A bottle nobody has described has no name to give -- no size,
                no shape, no sticker -- so it says what is missing instead,
                in the muted weight of a thing that is fine as it is. Gently,
                because a bar that has never measured anything is not doing
                it wrong; it is doing it the way the 2013 machine did.

                The same line in the same place as the name it becomes, so
                describing a bottle fills this card in rather than swapping
                it for a different one. */}
            <span
              className={`text-sm group-hover:underline ${
                described ? "font-medium" : "text-muted-foreground"
              }`}
            >
              {described
                ? vessel.capacity_ml
                  ? `${units.bottle(vessel.capacity_ml)} ${lead}`
                  : lead
                : "Not configured"}
            </span>
            {/* Nothing to report about a bottle nobody has configured: "never
                filled" is true of it and is not news, and it reads as a
                reproach beside a line that is already saying what is missing.
                The figures arrive with the size that makes them mean
                something. */}
            {described && (
              <span className="text-xs text-muted-foreground">
                {/* A vessel with a size but no fill has nothing to report as left,
              and "0 oz left" reads as empty rather than as unanswered -- so it
              says what it holds and stops there.

              The millilitres and not the percentage: the bar beside the pump's
              label is the percentage, and better at it than a number here. */}
                {full !== null && <> · {units.bottle(vessel.remaining_ml)} left</>}
                {" · "}
                {filledAgo(vessel.filled_at)}
              </span>
            )}
          </span>
        </button>
        {/* The figure the bar is drawing, in front of it. The bar is for
            comparing fifteen pumps down a page at a glance; the number is for
            the one card somebody has opened, where the question has stopped
            being "which of these needs a hand" and become "how much is in
            this". Already rounded and clamped by `percentFull`, so the two
            cannot disagree about a bottle that is nearly empty.

            Not on the collapsed row, where the badge is squeezed to fit a
            pump number, a name and a bar into 341px on a phone -- and where
            the bar is the right instrument anyway.

            Then the bar, where it is on the row above, so the eye finds the
            same answer in the same place whether the card is open or shut --
            and by the same rules, which is what sharing `Level` buys: no ∞ on
            a pump that does not answer, there being no sense in calling it
            unlimited. */}
        {full !== null && (
          <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{full}%</span>
        )}
        <Level d={d} />
      </div>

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
          with two litres standing on the machine. Edit is its size, its price
          and its shape, which used to be *New bottle* -- a bottle does not
          become a new bottle. */}
      <div className="flex flex-wrap items-center gap-2 px-3 py-2">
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
            it replaces the field styling instead of adding to it.

            Sized, and **not** `flex-1`. It was, with a basis that got smaller
            twice on the theory that the basis was the problem -- but a grower
            with no growing sibling takes every pixel of slack whatever it
            starts from, so an ingredient name of one word sat in a box six
            inches wide. It takes what it needs; the slack goes to the gap
            before the buttons, which is where the header row above puts its
            slack too. */}
        <div className="w-40 shrink-0 sm:w-48">
          <IngredientSelect
            list={ingredients}
            value={vessel.ingredient_id}
            onChange={onSetIngredient}
            aria-label={`What the vessel on dispenser ${vessel.dispenser_id} holds`}
          />
        </div>
        {/* Pushed to the right edge rather than left trailing the dropdown, so
            the three of them line up down a page of open cards.

            Grouped, and the margin on the group. On the first button alone it
            is the *first* one that gets pushed right, so on a phone -- where
            these wrap -- "Fill it up" ended up on the right of one line with
            the other two left on the next. */}
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {/* Nothing that needs a measurement, until there is one. Filling a
              bottle whose size nobody knows writes down an amount the machine
              cannot check, and *Partial fill* asks for a number against a
              total that does not exist. What is offered instead is the one
              thing that would make them mean something. */}
          {described ? (
            <>
              <Button size="sm" variant="secondary" title="Filled to the top" onClick={onFill}>
                Fill it up
              </Button>
              <Button size="sm" variant="ghost" title="Say how much went in" onClick={onPartial}>
                Partial fill
              </Button>
            </>
          ) : (
            <Button
              size="sm"
              variant="secondary"
              disabled={!vessel.ingredient_id}
              title={
                vessel.ingredient_id
                  ? "Say how big this bottle is and what it cost, and the machine starts counting what is left"
                  : "Nothing loaded in this dispenser"
              }
              onClick={onDescribe}
            >
              Configure bottle
            </Button>
          )}
          {/* *New bottle* used to be here, and a bottle does not become a new
              bottle -- the jug on pump 3 is the same jug however many times it
              is refilled from a different one. Entering a new bottle is
              entering a vessel, and that happens on the shelf.

              What it was doing for a bottle already on a pump was two things
              at once: correcting the size and re-pricing what goes into it.
              Both are edits, so this is Edit. */}
          {described && (
            <Button
              size="sm"
              variant="ghost"
              title="Its size, its price, its shape"
              onClick={onOpen}
            >
              Edit
            </Button>
          )}
        </div>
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
  //: Whether a bottle is being entered onto the shelf. A new bottle is a new
  //: vessel, so this is where one is made -- it used to be a button on a
  //: bottle already standing on a pump, which read as that bottle becoming a
  //: different one.
  const [entering, setEntering] = useState(false);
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
  const [putDown, setPutDown] = useState<Vessel[]>([]);
  //: The vessel a tap has just found, lit for a few seconds so somebody
  //: holding a jug can see which of fifteen rows it belongs to.
  const [lit, setLit] = useState<number | null>(null);
  //: Which vessel is being carried, as `vessel-<id>`. Null when nothing is,
  //: which is also what switches the drop targets off: a page full of live
  //: drop zones highlights under an ordinary mouse crossing it.
  const [dragging, setDragging] = useState<string | null>(null);
  const [ingredientList, setIngredientList] = useState<Ingredient[]>([]);
  //: The shapes a vessel can be, for the dropdown on each pump carrying one.
  const [shapes, setShapes] = useState<VesselType[]>([]);
  const [loading, setLoading] = useState(true);
  // Counted, not a flag: two rows changed in quick succession each have a
  // request in flight, and the first to land must not clear the notice.
  const [inFlight, setInFlight] = useState(0);
  const [savedAt, setSavedAt] = useState(0);
  const [mode, setMode] = useState<Mode>({ kind: "inspect" });
  //: How many bottles this run of tapping has got through, so somebody
  //: restocking can see it is working without reading the list.
  const [tally, setTally] = useState(0);
  // Read inside the scan handler, which is set up once and would otherwise
  // close over whichever mode was showing when the page loaded.
  const running = useRef<Mode>({ kind: "inspect" });
  // The same switch the glassware page reads. A vessel on a pump is a glass
  // with a tube in it -- one table, one switch. There was a second one for
  // bottles, from when they were a table of their own.
  const tagsOnBottles = Boolean(display.nfc_enabled && display.nfc_glasses);
  //: Whether this bar offers Forward, Reverse and Stop on each pump.
  const handRun = Boolean(display.manual_pump_control);
  //: Always, now. It used to appear only where the bar tagged its bottles,
  //: because an untagged one did not survive coming off a pump -- there was
  //: nothing a shelf could hold. Every bottle survives now, so every bottle
  //: needs somewhere to be put down, and a drop target that is not drawn is a
  //: drag with nowhere to go.
  const shelfShown = true;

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
    listVessels("shelf")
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

  /**
   * Light the row that vessel is on, and take it there.
   *
   * Cleared on a timer rather than on the next tap, so a bar going through a
   * crate does not leave fifteen rows lit behind it. The id and not a flag on
   * the row, because the row is replaced by every refresh and a flag on it
   * would go out at the next poll.
   */
  const show = (vesselId: number) => {
    setLit(vesselId);
    window.setTimeout(() => setLit((now) => (now === vesselId ? null : now)), 6000);
    // After paint: the card may have to open, and scrolling to where it was
    // lands short of where it ends up.
    window.setTimeout(
      () => document.getElementById(`vessel-${vesselId}`)?.scrollIntoView({ block: "center" }),
      60
    );
  };

  // A few pixels before a drag starts, so a click on the handle is still a
  // click. The same figure the other two dragging screens use.
  const sensors = useSensors(usePressSensor());

  const carriedId = dragging ? Number(dragging.replace("vessel-", "")) : 0;
  const carried =
    putDown.find((v) => v.id === carriedId) ??
    dispensers.find((d) => d.vessel?.id === carriedId)?.vessel ??
    null;

  /**
   * A bottle put down somewhere: on a pump, or on the shelf.
   *
   * Both directions are acts that already exist, and this is only the third
   * way of reaching them -- after the tag reader and the buttons. What it
   * must not become is a fourth set of rules: dropping onto a stocked pump is
   * refused by the server for the same reason tapping onto one is, and the
   * message says so.
   */
  const handleDragEnd = async ({ active, over }: DragEndEvent) => {
    setDragging(null);
    if (!over) return;

    const vesselId = Number(String(active.id).replace("vessel-", ""));
    const target = String(over.id);
    const from = dispensers.find((d) => d.vessel?.id === vesselId);
    const vessel = from?.vessel ?? putDown.find((v) => v.id === vesselId);
    if (!vessel) return;

    // 0 is the shelf, which is the one target that is not a pump.
    const pumpId = target === "shelf" ? 0 : Number(target.replace("pump-", ""));
    if (target !== "shelf" && !pumpId) return;
    // Dropped back where it came from, or onto the shelf from the shelf.
    if (pumpId ? from?.id === pumpId : !from) return;

    // Refused here as well as by the server, which is the one that decides.
    // Not to save the request -- to save the *flicker*: the move below happens
    // before anyone is asked, so letting this one through would put the jug on
    // pump 4, take it back, and explain why, in that order.
    const inTheWay = dispensers.find((d) => d.id === pumpId)?.vessel;
    if (inTheWay?.nfc_uid) {
      toast.error(`Dispenser ${pumpId} already has a bottle on it. Take that one off first.`);
      return;
    }

    // What to put back if the machine says no.
    const wereDispensers = dispensers;
    const werePutDown = putDown;

    // The move, on screen, now. A drag that waits for a round trip before the
    // thing being dragged arrives reads as a drag that did not work, and the
    // second attempt is what actually goes wrong.
    //
    // The vessel carries its own figures, so the bar and the millilitres are
    // right in the same frame. The status *word* on the receiving pump is the
    // one thing left to the read-back: it is the machine's answer, worked out
    // from whether this bar has sensors, which this page is not told.
    setDispensers((prev) => moved(prev, from?.id ?? null, pumpId || null, vessel));
    setPutDown((prev) => {
      const rest = prev.filter((v) => v.id !== vesselId);
      // Dropped on the shelf: it lands there. Dropped on a pump: so does
      // whatever was standing on that pump, because the server no longer
      // destroys it -- and a bottle that quietly leaves one list without
      // joining another is a bottle somebody has to reload the page to find.
      if (!pumpId) return [...rest, { ...vessel, dispenser_id: 0 }];
      return inTheWay ? [...rest, { ...inTheWay, dispenser_id: 0 }] : rest;
    });

    setInFlight((n) => n + 1);
    try {
      if (pumpId) {
        // Out of the answer rather than out of a second request, so the card
        // is right before any refetch lands and right if one never does.
        const landed = await loadDispenser(pumpId, { container_id: vesselId });
        setDispensers((prev) => standing(prev, pumpId, landed));
        toast.success(`On dispenser ${pumpId}, still holding what was in it`);
      } else {
        await unloadDispenser(from!.id);
        toast.success("On the shelf, still holding what was in it");
      }
      setSavedAt(Date.now());
    } catch (err) {
      // Both halves go back together: the jug was taken off one place and put
      // on another, and half of that undone is a jug in two places or none.
      setDispensers(wereDispensers);
      setPutDown(werePutDown);
      toast.error((err as Error).message);
    } finally {
      setInFlight((n) => n - 1);
      // Quietly, and whatever happened. A failure part way through is exactly
      // when the screen and the machine are most likely to disagree.
      load();
    }
  };

  /**
   * Throw a bottle away, off the shelf.
   *
   * The act the rest of this page now depends on. Nothing retires a vessel on
   * its own any more -- one taken off a pump is set down here holding what it
   * held -- so without somewhere to throw one away the shelf only ever grows,
   * and "the machine never destroys your stock" turns into "the machine never
   * lets you get rid of anything".
   *
   * Retired, not deleted, which is what `/retire` has always meant: what it
   * poured is real and the pour log points at it. What goes is its place on
   * the shelf and the claim on its tag, so the sticker can go on the next one.
   *
   * Off the list first. A bottle somebody has just binned should leave the
   * screen with the click, and the read-back in `finally` is what puts it back
   * if the machine disagreed.
   */
  // `useCallback` for the same reason `assign` has one: eslint's purity rule
  // reads a bare arrow called through `onClick={() => void bin(v)}` as render
  // work, and `Date.now()` in render is exactly what that rule is for.
  const bin = useCallback(
    async (vessel: Vessel) => {
      const were = putDown;
      setPutDown((prev) => prev.filter((v) => v.id !== vessel.id));
      setInFlight((n) => n + 1);
      try {
        await retireContainer(vessel.id);
        toast.success(`${vessel.ingredient_name || "That bottle"} is gone`);
        setSavedAt(Date.now());
      } catch (err) {
        setPutDown(were);
        toast.error((err as Error).message);
      } finally {
        setInFlight((n) => n - 1);
        load();
      }
    },
    [putDown, load]
  );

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

  // A bottle held against the reader, doing whatever somebody has said the
  // next tap is for. This page is open all evening, so the resting answer has
  // to be one that cannot change anything -- which used to mean the tap did
  // nothing at all, and a button called Nothing is a button that says the
  // reader is broken.
  //
  // Inspect is the resting answer now. A tap says *which* of fifteen pumps
  // that jug is standing on, which is the question somebody holding a jug
  // actually has, and it writes nothing.
  useEffect(() => {
    if (!tagsOnBottles) return;
    return watchScans(async (uid) => {
      const now = running.current;
      try {
        if (now.kind === "inspect") {
          const seen = await scanTag(uid);
          const vessel = seen.vessel;
          if (!vessel) {
            toast.error("That tag is not a bottle the machine knows");
            return;
          }
          // Lit rather than announced. A toast naming pump 7 still leaves
          // somebody counting down the page to find it; the row itself
          // answering is the whole point of doing this at the machine.
          show(vessel.id);
          toast.success(
            vessel.dispenser_id
              ? `${vessel.ingredient_name || "That bottle"} is on dispenser ${vessel.dispenser_id}`
              : `${vessel.ingredient_name || "That bottle"} is on the shelf`
          );
          setTally((n) => n + 1);
          return;
        }

        const result = await scanContainer(
          uid,
          now.kind === "stand" ? now.dispenserId : 0,
          now.kind === "stand" ? now.ingredientId : 0,
          now.kind === "stand" && Boolean(now.asFound)
        );
        const vessel = result.vessel;
        if (vessel) show(vessel.id);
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
    }, "staff");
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
        // The vessel it made, out of the answer. Without it the row keeps the
        // one that was standing there -- which has just been retired -- until
        // the refetch below lands, and that is a card showing the old bottle
        // under the new name.
        const made = await loadDispenser(dispenserId, { ingredient_id: ingredientId });
        setDispensers((prev) => standing(prev, dispenserId, made));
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
    // As wide as it needs to be and no wider. `columns` leaves room for the
    // shelf beside the pumps; without one there is nothing to leave room for,
    // and the page stayed 896px around a card that wants about 580 of it.
    <PageShell title="Dispensers" width={shelfShown ? "columns" : "wide"}>
      <AdvisorHint />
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
                  variant={mode.kind === "inspect" ? "default" : "secondary"}
                  onClick={() => pick({ kind: "inspect" })}
                  title="A tap says which pump that bottle is on, and changes nothing"
                >
                  Inspect
                </Button>
                <Button
                  size="sm"
                  variant={mode.kind === "refill" ? "default" : "secondary"}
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
                    mode.kind === "stand" && mode.dispenserId === d.id && !mode.asFound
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
                      mode.kind === "stand" && mode.dispenserId === d.id && mode.asFound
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
            {mode.kind === "stand" && !mode.ingredientId && (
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
              {mode.kind === "stand" && !mode.ingredientId ? (
                <span className="text-muted-foreground">
                  Pick that first. A pump that holds nothing pours nothing, so a tap now would only
                  be refused.
                </span>
              ) : mode.kind === "inspect" ? (
                <span className="text-muted-foreground">
                  {tally > 0 && (
                    <>
                      <span className="font-medium text-foreground">{tally}</span> found.{" "}
                    </>
                  )}
                  A tap lights the row that bottle is on, and writes nothing.
                </span>
              ) : (
                <>
                  <span className="font-medium">{tally}</span> tapped. Keep going, or pick something
                  else above.
                </>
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
      <DndContext
        sensors={sensors}
        onDragStart={({ active }: DragStartEvent) => setDragging(String(active.id))}
        onDragEnd={handleDragEnd}
        onDragCancel={() => setDragging(null)}
      >
        {/* Two columns: the pumps, and what is standing beside them. A jug
            comes off one and goes onto another all evening, and those were a
            page apart -- one at the top, one below fifteen cards. Side by
            side, a bottle can be dragged from one to the other without the
            screen moving. One column under `lg`, where there is no room for
            two and the shelf follows the pumps as it did. */}
        {/* Two tracks only when there is something to put in the second one.
            It declared both unconditionally, so a bar with no shelf reserved
            272px of the page for a column that was not rendered -- and the
            page was sized for it.

            35rem is what puts the *Fill it up* row exactly above the pump row
            beneath it: "Fill it up" over "Forward". That is the check worth
            using, because two rows of buttons that nearly line up read as a
            mistake, and the eye finds it well before a measurement does.

            52.75rem is the same 35 plus the gap plus the shelf, so a card is
            35rem whether or not one sits beside it. The cap is on the grid
            rather than the column so the shelf gets it too -- under `lg` the
            two stack, and a 35rem card above a 53rem shelf is the same
            mistake stood on its head. */}
        <div
          className={`mx-auto grid max-w-[35rem] items-start gap-3 ${
            shelfShown ? "lg:max-w-[52.75rem] lg:grid-cols-[minmax(0,1fr)_17rem]" : ""
          }`}
        >
          <div className="min-w-0 space-y-2">
            {dispensers.map((d) => {
              // Which drawing of this bottle is on screen. Never both: the
              // panel has the figures, the controls and the room for them, so
              // it wins while the card is open and the badge is what the card
              // says about the bottle while it is shut. Every bottle has a
              // panel now, described or not, so the rule is just the chevron.
              const badgeShown = Boolean(d.vessel) && !open.has(d.id);
              return (
                <DropZone key={d.id} id={`pump-${d.id}`} disabled={dragging === null}>
                  <Card
                    size="sm"
                    className={`${d.connected === false ? "border-destructive/50" : ""} ${
                      d.vessel && lit === d.vessel.id ? "ring-2 ring-primary" : ""
                    }`}
                    id={d.vessel ? `vessel-${d.vessel.id}` : undefined}
                  >
                    <Collapsible open={open.has(d.id)} onOpenChange={() => toggle(d.id)}>
                      <CardHeader className="pb-0">
                        {/* Everything the scan down the page asks, in two groups
                    rather than four columns: the pump and whether it is all
                    right, then the bottle and how much is left in it.

                    "OK" and "No pump" were out at the right margin, a column
                    away from the number they are about and hard against the
                    bottle's level bar -- so the reading of the machine and the
                    reading of the bottle sat next to each other looking like
                    one thing. Each now travels with what it describes.

                    `render`/`nativeButton` because a button may not contain
                    the chevron's own semantics -- see DrinkCard, same
                    reasoning. */}
                        {/* `min-w-0` because `CardHeader` is a grid, and a grid
                          item's automatic minimum size is its min-content --
                          so a row that will not shrink does not overflow the
                          card, it *widens* it. One long ingredient name pushed
                          its own card 15px past every other card on the page
                          and its chevron off the right edge. */}
                        <div className="flex w-full min-w-0 items-center gap-2">
                          <CollapsibleTrigger
                            render={<div />}
                            nativeButton={false}
                            className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 text-left"
                            aria-label={`Dispenser ${d.id}, ${d.ingredient_name || "nothing loaded"}`}
                          >
                            <CardTitle className="shrink-0 text-base">Dispenser {d.id}</CardTitle>
                            {d.pump_id != null && (
                              <span
                                className="shrink-0 text-xs text-muted-foreground tabular-nums"
                                title="The pump's own id. It goes with the pump if it moves to another position."
                              >
                                ID {pumpIdLabel(d.pump_id)}
                              </span>
                            )}
                            {/* The whole of what the dashed paragraph under here used to
                              say. It was three lines of red-bordered prose on a
                              card that is otherwise one line, repeated for every
                              unplugged position -- and it is advice for the one
                              moment somebody is looking into it, not a standing
                              fact about the bar. */}
                            <span
                              className="shrink-0 text-sm text-muted-foreground"
                              title={
                                d.connected === false
                                  ? "Nothing answers here, so nothing loaded on it can pour. Check the cable, then restart from System → Diagnostics."
                                  : undefined
                              }
                            >
                              {d.connected === false
                                ? "No pump"
                                : (STATUS_LABELS[d.level_state] ?? "Unknown")}
                            </span>
                            {/* The slack, taken before the bottle rather than
                              after it, which is the whole of what right-
                              justifies the badge.

                              A badge is sized to what is in it, so following
                              the status word left it starting at a different
                              x on every row -- fifteen pills down the page,
                              none of them lined up with the next. Against the
                              chevron they share an edge, and the eye has one
                              column to run down rather than a ragged one. */}
                            <span className="min-w-0 flex-1" aria-hidden />
                            {/* The bottle, drawn as one thing.

                              The glyph and the grip used to sit in a gutter to
                              the left of "Dispenser 1", which put them nearer
                              the pump than the thing they are about -- so it
                              read as a dispenser you could drag. A pump is
                              bolted to the machine. What comes off it is the
                              bottle, and the bottle is the thing holding the
                              vodka, so the three of them are one unit: pick it
                              up here, and what you are picking up says so.

                              Wherever there is one, which is every loaded pump.
                              It used to wait for somebody to describe the
                              bottle -- a tag, a size, a shape -- on the rule
                              that a bar which has said nothing should see
                              nothing new. What that produced was a row naming
                              an ingredient with no bottle anywhere near it,
                              which is the old model drawn over the new one:
                              the pump does not hold the vodka, the bottle
                              does, and there is always a bottle.

                              Nothing else comes with it. No figures, no level,
                              no fill buttons -- the outline and the glyph say
                              a bottle is there, and everything that would need
                              somebody to have measured it still waits to be
                              told. See `isDescribed`, which still guards all
                              of that.

                              And only while the panel below is not drawn. The
                              two were the same bottle twice -- a glyph and a
                              name up here, a glyph and a different name down
                              there, one object rendered as two things sitting
                              one above the other. Open, the panel is where the
                              bottle lives, and it takes the grip and the bar
                              with it; shut, this is. One bottle, one place,
                              always. */}
                            {badgeShown ? (
                              <span className="flex min-w-0 items-center gap-1.5 rounded-md border bg-muted/40 py-0.5 pl-1 pr-2">
                                {/* On every bottle, tagged or not. The grip was
                                  the tagged ones' alone because dragging an
                                  untagged one off a pump destroyed it, and a
                                  drag is far too easy to do by accident to
                                  mean that. Taking one off now puts it on the
                                  shelf like anything else -- see
                                  `ws_dispenser_unload` -- so there is nothing
                                  left for the rule to protect. */}
                                <DragHandle
                                  id={`vessel-${d.vessel!.id}`}
                                  label={`Move ${d.ingredient_name || "this bottle"} off dispenser ${d.id}`}
                                />
                                <BottleWine
                                  className="h-3.5 w-3.5 shrink-0 text-foreground/70"
                                  aria-hidden
                                />
                                <span className="truncate text-sm">
                                  {d.ingredient_name || "nothing loaded"}
                                </span>
                                {/* Inside the badge, because how full it is is
                                    a fact about this bottle and not about the
                                    pump it happens to be standing on. */}
                                <Level d={d} />
                              </span>
                            ) : d.vessel ? null : (
                              /* A pump with nothing on it. Not the same as a
                                 badge that has handed over to the panel below,
                                 which is the other way this slot can be empty
                                 -- and saying "nothing loaded" over an open
                                 card describing a mason jar of water was one
                                 row of the card contradicting the next. */
                              <span className="truncate text-sm text-muted-foreground">
                                nothing loaded
                              </span>
                            )}
                            <ChevronDown
                              className={`h-4 w-4 shrink-0 text-muted-foreground transition-transform ${
                                open.has(d.id) ? "rotate-180" : ""
                              }`}
                              aria-hidden
                            />
                          </CollapsibleTrigger>
                        </div>
                      </CardHeader>
                      <CollapsibleContent>
                        <CardContent className="space-y-3 pt-3">
                          {/* What is loaded, asked of the bottle, in one place.

                  It was asked in two: of the vessel in the panel below where
                  somebody had described one, and of the pump in a bare row of
                  controls where nobody had. Two arrangements of the same
                  question, and a bar crossing from one to the other watched
                  the card it had been using replaced by a different card --
                  which is a poor reward for finally saying how big a bottle
                  is.

                  One panel, in both states. A bottle nobody has described
                  wears the same shape and says so in the line where its name
                  will go; describing it fills the card in rather than
                  swapping it. See `isDescribed`, which still decides what the
                  figures and the fill buttons wait for. */}
                          <div className="space-y-2">
                            {/* A pump with nothing on it. Not a bottle panel:
                                there is no bottle, and drawing one for a pump
                                that is pumping air is the sentence this whole
                                model exists to delete. Just the control that
                                puts something there, which is what stocking an
                                empty pump has always been -- one dropdown, one
                                click, and the vessel it writes underneath
                                arrives with it. */}
                            {!d.vessel && (
                              <div className="flex flex-wrap items-center gap-2">
                                <Thumb
                                  item={{ name: "?", image_light: "", image_dark: "" }}
                                  size={36}
                                />
                                <div className="w-40 shrink-0 sm:w-48">
                                  <IngredientSelect
                                    list={ingredientList}
                                    value={0}
                                    onChange={(id) => assign(d.id, id)}
                                    aria-label={`Ingredient in dispenser ${d.id}`}
                                  />
                                </div>
                              </div>
                            )}
                            {d.vessel && (
                              <VesselBlock
                                d={d}
                                vessel={d.vessel}
                                ingredients={ingredientList}
                                onOpen={() => setDetails(d.id)}
                                // Said of the vessel, and the pump follows. Through the
                                // vessel rather than the pump because the pump will
                                // refuse to be told anything about a tagged jug -- which
                                // is the rule this whole arrangement rests on.
                                //
                                // Except where nobody has described the bottle, which is
                                // the plainest act on this page: one dropdown, one click,
                                // and the machine re-reads its levels afterwards because
                                // a dispenser changing hands makes the old reading stale.
                                // `assign` is that path and it is the one Workflow A has
                                // always used; there is no tagged jug it could be lying
                                // about, because nobody has tagged anything.
                                onSetIngredient={(id) =>
                                  isDescribed(d.vessel!)
                                    ? handleAction("What it holds", () =>
                                        saveContainer(d.vessel!.id, { ingredient_id: id })
                                      )
                                    : assign(d.id, id)
                                }
                                onFill={() =>
                                  handleAction(
                                    `${d.ingredient_name || "That bottle"} is full`,
                                    async () => {
                                      // No body: an empty fill means to the top, which is
                                      // the only thing this button has ever meant.
                                      const filled = await refillContainer(d.vessel!.id);
                                      // Out of the answer rather than out of a second
                                      // request. The row that comes back *is* the new one,
                                      // so the card is right before any refetch lands and
                                      // right even if one never does.
                                      setDispensers((prev) => standing(prev, d.id, filled));
                                      load();
                                    }
                                  )
                                }
                                onPartial={() => setPartial(d.id)}
                                onDescribe={() => setPricing(d.id)}
                              />
                            )}
                            {/* Not a fault, but worth saying: a drink pours the amount it
                    asked for from one of them, not that amount from each.
                    Indented to the text column above rather than the card, so
                    it reads as another line about this pump. */}
                            {duplicates.has(d.id) && (
                              <p className="text-xs text-muted-foreground">
                                Also in dispenser {duplicates.get(d.id)!.join(" and ")}. Drinks pour
                                from whichever is emptier, so one runs dry and can be swapped while
                                the other keeps going.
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
                                  onClick={() =>
                                    handleAction("Running forward", () => dispenserOn(d.id))
                                  }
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
                </DropZone>
              );
            })}
          </div>

          {/* What is off the pumps and still holding something.

              A column rather than a card at the foot of the page, because it
              is half of a two-handed job: a jug comes off one pump and goes
              onto another, and those two were a page apart.

              Always, empty or not, because an empty shelf is where the first
              one gets dropped -- a target that appears once it already has
              something in it cannot be used to put the first thing there. It
              used to be drawn only where the bar tagged its bottles, on the
              argument that an untagged one has no identity off its pump and
              so no shelf to sit on. It has one now.

              Here rather than on the glassware page, which is where these
              used to land. A four-litre jug of orange juice listed among the
              tumblers is filed by what it is made of rather than by what it
              is for, and the one question worth asking about it -- how much
              is left -- is not asked on that page. */}
          {shelfShown && (
            <DropZone id="shelf" disabled={dragging === null} className="lg:sticky lg:top-4">
              <Card size="sm">
                <CardHeader className="pb-0">
                  {/* The one place a bottle comes into existence, and it is
                      offered to every bar now. It used to want a tag, on the
                      rule that the shelf is for a bottle you can find again
                      by tapping it -- so a bar with no reader had no way to
                      enter the case it had just bought, only to drag bottles
                      off pumps it had already stocked. */}
                  <CardTitle className="flex items-center justify-between gap-2 text-base">
                    On the shelf
                    <Button
                      size="sm"
                      variant="secondary"
                      title="Enter a bottle that has just arrived"
                      onClick={() => setEntering(true)}
                    >
                      New bottle
                    </Button>
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 pt-3">
                  {/* Folded, so a case of six is one row and a count rather
                      than six lines nobody can scan. The rows underneath are
                      still six -- see `shelfGroups` for why that is the right
                      way round. */}
                  {shelfGroups(putDown).map(({ key, vessel, count }) => {
                    // Not when it is the ingredient's name said again, which
                    // is what a whole case labelled "Gin" produces: the line
                    // above already says Gin, and "25.4 oz Gin" under it reads
                    // as a second, different fact. Same rule as the label
                    // against the lead below -- see "11.8 oz 7 · 7".
                    const named = vesselNames(vessel).lead;
                    const lead = named === vessel.ingredient_name ? "" : named;
                    // Built up rather than written inline, because every part
                    // of it is optional and an untagged bottle nobody has
                    // measured has none of them -- which drew an empty grey
                    // line under the name. There is nothing more to say about
                    // that bottle than what it holds, so it says that and
                    // stops.
                    const detail = [
                      vessel.capacity_ml
                        ? `${units.bottle(vessel.capacity_ml)} ${lead}`.trim()
                        : lead,
                      // The label if somebody wrote one on it, and never the
                      // tag's number. `vesselNames` falls back to the uid,
                      // which is right where the number is the only way to
                      // tell two identical jars apart -- and here it filled
                      // the line with 3049029380 and pushed out how much was
                      // left. Unless it is already the lead, which it is for a
                      // vessel with a label and no shape: that read
                      // "11.8 oz 7 · 7".
                      vessel.label && vessel.label !== lead ? vessel.label : "",
                      percentFull(vessel) !== null
                        ? `${units.bottle(vessel.remaining_ml)} left`
                        : "",
                    ]
                      .filter(Boolean)
                      .join(" · ");
                    return (
                      <div
                        key={key}
                        id={`vessel-${vessel.id}`}
                        className={`flex items-center gap-2 rounded-md text-sm ${
                          lit === vessel.id ? "ring-2 ring-primary" : ""
                        }`}
                      >
                        {/* The group's first bottle, which is the one a drag
                            moves. Any of them would do -- that they are
                            interchangeable is the whole reason they are drawn
                            as one row. */}
                        <DragHandle
                          id={`vessel-${vessel.id}`}
                          label={
                            count > 1
                              ? `Move one of the ${count} ${vessel.ingredient_name || "bottles"} to a pump`
                              : `Move ${vessel.ingredient_name || "this bottle"} to a pump`
                          }
                        />
                        <BottleWine
                          className="h-4 w-4 shrink-0 text-muted-foreground"
                          aria-hidden
                        />
                        <span className="min-w-0 flex-1 truncate">
                          {/* In front of the name, where a count is read. The
                              × is not an x: it is a multiplication sign, and
                              a screen reader says "two times" rather than
                              spelling a letter. */}
                          {count > 1 && <span className="tabular-nums">{count}× </span>}
                          {vessel.ingredient_name || "Something"}
                          {detail && (
                            <span className="block truncate text-xs text-muted-foreground">
                              {detail}
                            </span>
                          )}
                        </span>
                        {/* The bin, which until now did not exist anywhere.
                            Nothing on the machine destroys a bottle on its own
                            any more -- taking one off a pump sets it down here
                            instead of retiring it -- and the whole of that
                            rule rests on somebody being able to throw one
                            away on purpose. Without this the shelf fills up
                            and there is no floor.

                            One bottle, like the grip beside it: everything on
                            this row is about one of them, and a click that
                            binned a case of six would be the accident this
                            arrangement exists to prevent. */}
                        <Button
                          variant="ghost"
                          size="icon"
                          className="h-7 w-7 shrink-0 text-muted-foreground hover:text-destructive"
                          disabled={inFlight > 0}
                          aria-label={
                            count > 1
                              ? `Throw away one of the ${count} ${vessel.ingredient_name || "bottles"}`
                              : `Throw away this ${vessel.ingredient_name || "bottle"}`
                          }
                          title="Throw it away. What it poured is kept; its tag comes free."
                          onClick={() => void bin(vessel)}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    );
                  })}
                  {putDown.length === 0 && (
                    <p className="text-xs text-muted-foreground">
                      Nothing here. Enter a new bottle, or drag one off a pump to set it down with
                      what is in it.
                    </p>
                  )}
                  {/* Said once for the card rather than on every row. */}
                  {putDown.length > 0 && (
                    <p className="pt-1 text-xs text-muted-foreground">
                      {tagsOnBottles
                        ? "Drag one onto a pump, or tap it there with Put back as it was."
                        : "Drag one onto a pump to put it back with what is in it."}
                    </p>
                  )}
                </CardContent>
              </Card>
            </DropZone>
          )}
        </div>

        {/* What is being carried, under the cursor. Named rather than drawn as
            a copy of the row: a row lifted out of a column is wider than
            anywhere it can be dropped. */}
        <DragOverlay>
          {carried && (
            <div className="rounded-md border bg-background px-3 py-1.5 text-sm font-medium shadow-lg">
              {carried.ingredient_name || "That bottle"}
            </div>
          )}
        </DragOverlay>
      </DndContext>

      {dispensers.length > 0 && <SaveStatus saving={inFlight > 0} savedAt={savedAt} />}

      {dispensers.length === 0 && (
        <p className="text-center text-muted-foreground pt-4">
          No dispensers found. Make sure the backend is running.
        </p>
      )}

      {partial !== null &&
        (() => {
          const pump = dispensers.find((d) => d.id === partial);
          if (!pump?.vessel) return null;
          return (
            <PartialFillDialog
              vessel={pump.vessel}
              ingredient={ingredientList.find((b) => b.id === pump.ingredient_id)}
              onClose={() => setPartial(null)}
              onFilled={load}
            />
          );
        })()}

      {details !== null &&
        (() => {
          const pump = dispensers.find((d) => d.id === details);
          if (!pump?.vessel) return null;
          const id = pump.vessel.id;
          return (
            <VesselDialog
              vessel={pump.vessel}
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
              onSetSize={(capacity_ml) =>
                handleAction(capacity_ml ? "Size set" : "Unmeasured, so it stops counting", () =>
                  saveContainer(id, { capacity_ml })
                )
              }
              // The catalogue, which is what a fill is priced from. Not a
              // refill: correcting what a bottle costs is not somebody saying
              // a fresh one went on, and doing both would re-stamp a jug
              // that has been standing there half full.
              onPriceBottle={(bottle) =>
                handleAction("Priced, from the next fill on", () =>
                  loadBottle(pump.ingredient_id, bottle)
                )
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

      {entering && (
        <NewBottleDialog
          ingredients={ingredientList}
          tagsOn={tagsOnBottles}
          onClose={() => setEntering(false)}
          onSaved={load}
        />
      )}

      {pricing !== null &&
        (() => {
          const pump = dispensers.find((d) => d.id === pricing);
          const ingredient = ingredientList.find((b) => b.id === pump?.ingredient_id);
          return ingredient ? (
            <BottleDialog
              ingredient={ingredient}
              container={pump?.vessel}
              onClose={() => setPricing(null)}
              onSaved={load}
            />
          ) : null;
        })()}
    </PageShell>
  );
}
