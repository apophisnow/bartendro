import { useState, useEffect, useMemo } from "react";
import { toast } from "sonner";
import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import {
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Eye,
  EyeOff,
  GripVertical,
  Plus,
  Trash2,
} from "lucide-react";
import type { Drink, DrinkStyle } from "@/types";
import {
  arrangeRecipes,
  deleteStyle,
  fetchStyles,
  fetchTrending,
  saveOptions,
  saveStyles,
} from "@/api";
import {
  flattenMenu,
  menuSections,
  moveSection,
  planMove,
  sectionDrafts,
  visibleRows,
  type MenuRow,
  type MenuSection,
} from "@/lib/menuOrder";
import { popularDrinks, recentCounts, TRENDING_HOURS } from "@/lib/popular";
import { isHandCrafted, isVirgin } from "@/lib/sections";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import Thumb from "@/components/Thumb";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";

/**
 * The menu, as an order you arrange rather than one alphabetical order decides.
 *
 * Drinks drag; sections move by their own control. Nesting a drag inside a
 * drag -- picking up a heading and carrying its drinks with it -- is a lot of
 * machinery for a list that is two deep, and the arrows are easier to hit on a
 * touchscreen than a heading you must grab without catching a drink.
 *
 * Two of the headings are the machine's own: Popular, which is whatever has
 * been poured lately, and Other, which is whatever nobody filed. They are here
 * rather than hidden because they are on the menu whether the operator can see
 * them or not -- and because the only place a switch for one makes sense is on
 * the heading it turns off. Both move like any other section; neither can be
 * deleted; Popular takes no drinks, since there is no way to write down that
 * one belongs there.
 */

const COLLAPSED_KEY = "barbot.menuSections.collapsed";

/** Which sections are folded up. A convenience, so refused storage is fine. */
function readCollapsed(): Set<number> {
  try {
    const raw = localStorage.getItem(COLLAPSED_KEY);
    return new Set<number>(raw ? JSON.parse(raw) : []);
  } catch {
    return new Set<number>();
  }
}

export default function MenuArranger({
  drinks,
  onChanged,
}: {
  drinks: Drink[];
  /** Re-read the recipes after anything lands, so the rest of the page agrees. */
  onChanged: () => void;
}) {
  const { options: display, reload: reloadDisplay } = useDisplayOptions();
  const [styles, setStyles] = useState<DrinkStyle[]>([]);
  const [recent, setRecent] = useState<ReadonlyMap<number, number>>(new Map());
  const [dragging, setDragging] = useState<string | null>(null);
  const [adding, setAdding] = useState("");
  const [busy, setBusy] = useState(false);
  const [collapsed, setCollapsed] = useState<Set<number>>(readCollapsed);

  useEffect(() => {
    try {
      localStorage.setItem(COLLAPSED_KEY, JSON.stringify([...collapsed]));
    } catch {
      // Not worth telling anyone about.
    }
  }, [collapsed]);

  useEffect(() => {
    fetchStyles()
      .then(setStyles)
      .catch((err) => toast.error((err as Error).message));
  }, []);

  useEffect(() => {
    // Only to show what is in Popular. Nothing here depends on it arriving:
    // without it the all-time count stands in, which is what the menu does.
    fetchTrending({ hours: TRENDING_HOURS })
      .then((t) => setRecent(recentCounts(t)))
      .catch(() => undefined);
  }, []);

  // Memoised on the four values rather than on `display`, which is a new
  // object after every live refresh. `laidOut` is compared by identity below
  // to decide whether to throw away an optimistic drop, so a descriptor built
  // fresh each render would wipe every drag before the machine answered.
  const dynamic = useMemo(
    () => ({
      popular: {
        name: display.popular_label,
        sort_order: display.popular_rank,
        shown: display.show_popular,
      },
      unfiled: {
        name: display.unfiled_label,
        sort_order: display.unfiled_rank,
        shown: display.show_unfiled,
      },
      virgin: {
        name: display.virgin_label,
        sort_order: display.virgin_rank,
        shown: display.show_virgin,
      },
      handcrafted: {
        name: display.handcrafted_label,
        sort_order: display.handcrafted_rank,
        shown: display.show_handcrafted,
      },
    }),
    [
      display.popular_label,
      display.popular_rank,
      display.show_popular,
      display.unfiled_label,
      display.unfiled_rank,
      display.show_unfiled,
      display.virgin_label,
      display.virgin_rank,
      display.show_virgin,
      display.handcrafted_label,
      display.handcrafted_rank,
      display.show_handcrafted,
    ]
  );
  const sections = useMemo(() => menuSections(styles, dynamic), [styles, dynamic]);
  // What goes under each worked-out heading, shown to the operator so they
  // can see what a heading holds before deciding where to put it. The same
  // rules the guest's menu uses, from the same two modules.
  const previews = useMemo(
    () => ({
      popular: popularDrinks(drinks, recent),
      virgin: drinks.filter((d) => isVirgin(d, display.virgin_allows_bitters)),
      handcrafted: drinks.filter(isHandCrafted),
    }),
    [drinks, recent, display.virgin_allows_bitters]
  );
  const laidOut = useMemo(
    () => flattenMenu(sections, drinks, previews),
    [sections, drinks, previews]
  );

  // Held locally so a drop can be shown before the machine has agreed to it,
  // and replaced whenever the sections or recipes underneath it change.
  const [rows, setRows] = useState<MenuRow[]>(laidOut);
  const [shown, setShown] = useState(laidOut);
  if (laidOut !== shown) {
    setShown(laidOut);
    setRows(laidOut);
  }

  // What is on screen, which is not what the arithmetic runs on: `rows` stays
  // the whole menu so a drop into a folded section renumbers what is inside
  // it. See visibleRows. dnd-kit gets the visible keys only, because a
  // sortable with no element behind it is a droppable it cannot measure.
  const visible = useMemo(() => visibleRows(rows, collapsed), [rows, collapsed]);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  );

  const handleDragEnd = async ({ active, over }: DragEndEvent) => {
    setDragging(null);
    if (!over || active.id === over.id) return;

    const { rows: next, writes } = planMove(rows, String(active.id), String(over.id));
    if (writes.length === 0) return;

    const before = rows;
    setRows(next);
    try {
      await arrangeRecipes(writes);
      onChanged();
    } catch (err) {
      setRows(before);
      toast.error((err as Error).message);
    }
  };

  /**
   * The section list as arranged: names, positions, and the dynamic two.
   *
   * One path for every heading edit, because one endpoint now owns the
   * arrangement -- it writes a row's position to its column and a dynamic
   * one's to a setting, in a single commit, so a drag cannot renumber the
   * sections around headings that stayed where they were.
   */
  const commitSections = async (next: MenuSection[], done?: string) => {
    const before = styles;
    setBusy(true);
    try {
      const saved = await saveStyles(sectionDrafts(next));
      setStyles(
        saved.map((s) => ({ ...s, drinks: styles.find((o) => o.id === s.id)?.drinks ?? 0 }))
      );
      // The dynamic headings' names and places are settings, so the screens
      // drawing the menu learn them from there.
      reloadDisplay();
      if (done) toast.success(done);
      onChanged();
    } catch (err) {
      setStyles(before);
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const move = (id: number, delta: number) => {
    const next = moveSection(sections, id, delta);
    if (next.map((s) => s.id).join() !== sections.map((s) => s.id).join()) commitSections(next);
  };

  const rename = (section: MenuSection, name: string) =>
    commitSections(sections.map((s) => (s.id === section.id ? { ...s, name } : s)));

  /** One setting, with nothing to renumber, so it goes the ordinary way. */
  const setOption = async (key: string, value: boolean) => {
    setBusy(true);
    try {
      await saveOptions({ [key]: value });
      reloadDisplay();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  /**
   * On the menu, or off it. One path for both kinds of heading.
   *
   * Through the arrangement endpoint rather than through the settings, even
   * for a dynamic heading whose answer lands in an option: it is the endpoint
   * that knows a dynamic section's three settings stand in for an ordinary
   * one's three columns, and asking it means the screen does not have to.
   * `commitSections` then reloads both, which is what it already did for a
   * rename.
   */
  const setShownOnMenu = (section: MenuSection, on: boolean) =>
    commitSections(sections.map((s) => (s.id === section.id ? { ...s, shown: on } : s)));

  const remove = async (id: number, name: string) => {
    setBusy(true);
    try {
      const { unfiled } = await deleteStyle(id);
      setStyles((prev) => prev.filter((s) => s.id !== id));
      toast.success(
        unfiled > 0
          ? `${name} removed. ${unfiled} ${unfiled === 1 ? "drink is" : "drinks are"} now unfiled.`
          : `${name} removed`
      );
      onChanged();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const add = () => {
    const name = adding.trim();
    if (!name) return;
    setAdding("");

    // Last of the sections that hold what you file, which means above Other
    // rather than below it. Other is the leftovers, and a menu that reads
    // Classics, Tiki, Other, Featured puts a heading somebody just made
    // underneath the drinks they have not got round to filing.
    const made = { id: 0, name, dynamic: "" as const, accepts: true, sort_order: 0, shown: true };
    const last = sections.findIndex((s) => s.dynamic === "unfiled");
    const next = [...sections];
    next.splice(last === -1 ? next.length : last, 0, made);

    // Renumbered densely here rather than left to the server, because the
    // whole list is about to travel and every position in it has to agree.
    commitSections(
      next.map((s, i) => ({ ...s, sort_order: i })),
      `${name} added, below your other sections`
    );
  };

  const order = sections.map((s) => s.id);
  const draggedDrink =
    dragging?.startsWith("drink:") && rows.find((r) => r.kind === "drink" && r.key === dragging);

  return (
    <div className="space-y-4">
      {/* Above the list, not below it.

          It was under the last section, which on a bar with eighty recipes is
          a screen and a half of scrolling past drinks -- so the one control
          that makes a section was the hardest thing here to find, and the
          screen read as somewhere you could only rearrange what already
          existed. A card, because this is the thing the tab is named after. */}
      <div className="bg-card space-y-3 rounded-lg border p-3">
        <div>
          <h2 className="text-sm font-semibold">Menu sections</h2>
          <p className="text-xs text-muted-foreground">
            Headings on the drinks menu, in the order shown here. Drag a drink to move it between
            them or up and down within one; sections move with the arrows.
          </p>
        </div>
        <div className="flex gap-2">
          <Input
            value={adding}
            onChange={(e) => setAdding(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && add()}
            placeholder="Tiki, Classics, Featured…"
            aria-label="New section name"
          />
          <Button variant="secondary" onClick={add} disabled={!adding.trim() || busy}>
            <Plus className="mr-1 h-4 w-4" />
            Add section
          </Button>
        </div>
        {/* Folding everything is the point of folding at all: the running
            order of a menu is a dozen headings, and it is buried in eighty
            drinks until you can put them away. */}
        <Button
          variant="ghost"
          size="sm"
          className="-ml-2"
          onClick={() =>
            setCollapsed(collapsed.size ? new Set() : new Set(sections.map((s) => s.id)))
          }
        >
          {collapsed.size ? (
            <ChevronDown className="mr-1.5 h-3.5 w-3.5" />
          ) : (
            <ChevronRight className="mr-1.5 h-3.5 w-3.5" />
          )}
          {collapsed.size ? "Show the drinks" : "Sections only"}
        </Button>
      </div>

      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        onDragStart={({ active }: DragStartEvent) => setDragging(String(active.id))}
        onDragEnd={handleDragEnd}
        onDragCancel={() => setDragging(null)}
      >
        <SortableContext
          items={visible.filter((r) => r.kind !== "preview").map((r) => r.key)}
          strategy={verticalListSortingStrategy}
        >
          <div className="space-y-1">
            {visible.map((row) =>
              row.kind === "style" ? (
                <SectionHeader
                  key={row.key}
                  id={row.key}
                  section={row.section}
                  count={row.count}
                  busy={busy}
                  first={row.section.id === order[0]}
                  last={row.section.id === order[order.length - 1]}
                  shownOnMenu={row.section.shown}
                  folded={collapsed.has(row.section.id)}
                  onMove={(delta) => move(row.section.id, delta)}
                  onRename={(name) => rename(row.section, name)}
                  onShowOnMenu={(on) => setShownOnMenu(row.section, on)}
                  allowsBitters={display.virgin_allows_bitters}
                  onAllowBitters={(on) => setOption("virgin_allows_bitters", on)}
                  onFold={() =>
                    setCollapsed((prev) => {
                      const next = new Set(prev);
                      if (next.has(row.section.id)) next.delete(row.section.id);
                      else next.add(row.section.id);
                      return next;
                    })
                  }
                  onRemove={() => remove(row.section.id, row.section.name)}
                />
              ) : (
                <DrinkRow
                  key={row.key}
                  id={row.key}
                  drink={drinks.find((d) => d.id === row.drink.id)}
                  readOnly={row.kind === "preview"}
                />
              )
            )}
          </div>
        </SortableContext>

        <DragOverlay>
          {draggedDrink && draggedDrink.kind === "drink" && (
            <div className="rounded-md border bg-background px-3 py-1.5 font-medium shadow-lg">
              {draggedDrink.drink.name}
            </div>
          )}
        </DragOverlay>
      </DndContext>
    </div>
  );
}

/** What a heading the machine works out says about itself. */
const AUTOMATIC: Record<string, string> = {
  popular: "The most-poured drinks of the last week.",
  unfiled: "Every recipe you have not put in a section.",
  virgin: "Every recipe with no alcohol in it.",
  // A garnish alone is not one, and the sentence saying so has gone: it
  // answered a question nobody had asked yet, and the rule is one line away in
  // `isHandCrafted`, where the reasoning belongs. A section drawn from this is
  // the thing that tells somebody what is in it.
  handcrafted: "Every recipe with a manual step.",
};

function SectionHeader({
  id,
  section,
  count,
  busy,
  first,
  last,
  shownOnMenu,
  allowsBitters,
  onAllowBitters,
  folded,
  onMove,
  onRename,
  onShowOnMenu,
  onFold,
  onRemove,
}: {
  id: string;
  section: MenuSection;
  count: number;
  busy: boolean;
  first: boolean;
  last: boolean;
  shownOnMenu: boolean;
  /** Only a Virgin heading has these: whether a dash of bitters is allowed. */
  allowsBitters?: boolean;
  onAllowBitters?: (on: boolean) => void;
  folded: boolean;
  onMove: (delta: number) => void;
  onRename: (name: string) => void;
  onShowOnMenu: (on: boolean) => void;
  onFold: () => void;
  onRemove: () => void;
}) {
  // Droppable only where a drink can actually land. A bare `disabled: true`
  // turns off both halves, and dnd-kit leaves a disabled droppable out of
  // collision detection entirely -- which is why dropping a drink onto a
  // heading used to do nothing at all, however carefully you aimed.
  const { setNodeRef } = useSortable({
    id,
    disabled: { draggable: true, droppable: !section.accepts },
  });
  const [name, setName] = useState(section.name);
  const [saved, setSaved] = useState(section.name);
  // Follow a rename that came from anywhere else, without fighting the typing.
  if (section.name !== saved) {
    setSaved(section.name);
    setName(section.name);
  }

  const automatic = section.dynamic !== "";

  return (
    <div
      ref={setNodeRef}
      className="mt-4 flex flex-wrap items-center gap-2 border-y bg-foreground/[0.06] px-2 py-1.5 first:mt-0"
    >
      {/* Left of the name, so a column of them reads down the page. Its own
          button rather than the whole heading, because the heading is a text
          field and clicking into a name to edit it must not fold the section
          under your cursor. */}
      <Button
        variant="ghost"
        size="icon"
        className="h-8 w-8 shrink-0"
        onClick={onFold}
        aria-expanded={!folded}
        aria-label={folded ? `Show the drinks in ${section.name}` : `Fold up ${section.name}`}
      >
        {folded ? <ChevronRight className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
      </Button>

      {/* Whether it is on the menu, said as the thing an eye says.

          It was a switch out at the right margin, a column away from the
          heading it governs and in among the arrows that move it -- so the one
          fact worth reading down this list, which of these a guest sees, was
          the hardest thing on the row to find. In front of the name it is read
          in the same movement as the name, and a column of open and shut eyes
          answers the question for the whole menu at a glance.

          On every heading. It used to be on the four the machine works out,
          because those have no row to delete and so needed some way to be
          refused -- and a section somebody typed could only be deleted, which
          unfiles every drink under it. Tiki comes off the menu in February and
          back on in June, and that is not the same act. */}
      <Button
        variant="ghost"
        size="icon"
        className={`h-8 w-8 shrink-0 ${shownOnMenu ? "" : "text-muted-foreground"}`}
        disabled={busy}
        aria-pressed={shownOnMenu}
        aria-label={`Show ${section.name} on the menu`}
        title={
          shownOnMenu ? `Take ${section.name} off the menu` : `Put ${section.name} on the menu`
        }
        onClick={() => onShowOnMenu(!shownOnMenu)}
      >
        {shownOnMenu ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4" />}
      </Button>

      <Input
        value={name}
        onChange={(e) => setName(e.target.value)}
        onBlur={() => name.trim() && name !== section.name && onRename(name.trim())}
        onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
        aria-label={`Name of the ${section.name} section`}
        className="h-8 max-w-56 border-transparent bg-transparent font-semibold tracking-wide uppercase shadow-none hover:border-input focus-visible:border-input"
      />

      <span className="text-xs tabular-nums text-muted-foreground">{count}</span>

      {/* What goes with it, for the headings whose drinks leave the menu when
          the heading does: a section somebody made, and Other. The other three
          are second homes -- a drink is in Popular *and* in Classics -- so
          turning one off takes away a heading and no drinks.

          Said as a count because an operator turning this off is entitled to
          know what goes with it, and because the drinks are folded up out of
          sight at the moment they would find out. */}
      {!shownOnMenu && count > 0 && (section.dynamic === "" || section.dynamic === "unfiled") && (
        <span className="text-xs text-muted-foreground">
          {count} {count === 1 ? "drink is" : "drinks are"} off the menu
        </span>
      )}

      {automatic && (
        <span className="flex items-center gap-2 text-xs text-muted-foreground">
          <span className="rounded border px-1.5 py-0.5 text-[10px] tracking-wide uppercase">
            Automatic
          </span>
          {AUTOMATIC[section.dynamic]}
          {/* Beside the rule it changes, because it is a clause of that rule
              rather than a setting of its own -- and the only place somebody
              reading "every recipe with no alcohol in it" can find out what
              the machine does about a dash of Angostura. */}
          {section.dynamic === "virgin" && onAllowBitters && (
            <label className="flex items-center gap-1.5">
              <Switch
                size="sm"
                checked={allowsBitters}
                disabled={busy}
                onCheckedChange={onAllowBitters}
                aria-label="Allow a dash of bitters in a virgin drink"
              />
              Allow a dash of bitters
            </label>
          )}
        </span>
      )}

      <span className="ml-auto flex items-center gap-0.5">
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8"
          disabled={busy || first}
          aria-label={`Move ${section.name} up`}
          onClick={() => onMove(-1)}
        >
          <ChevronUp className="h-4 w-4" />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8"
          disabled={busy || last}
          aria-label={`Move ${section.name} down`}
          onClick={() => onMove(1)}
        >
          <ChevronDown className="h-4 w-4" />
        </Button>
        {!automatic && (
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8"
            disabled={busy}
            aria-label={`Remove the ${section.name} section`}
            onClick={onRemove}
          >
            <Trash2 className="h-4 w-4" />
          </Button>
        )}
      </span>
    </div>
  );
}

function DrinkRow({ id, drink, readOnly }: { id: string; drink?: Drink; readOnly?: boolean }) {
  const {
    attributes,
    listeners,
    setNodeRef,
    setActivatorNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id, disabled: Boolean(readOnly) });

  if (!drink) return null;

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={`bg-card flex items-center gap-2 rounded-md border py-1.5 pr-3 pl-1 ${
        isDragging ? "opacity-40" : ""
      } ${readOnly ? "opacity-70" : ""}`}
    >
      {readOnly ? (
        // No handle, because there is nothing to do with it: what is in here
        // is decided by what people have been ordering.
        <span className="w-6" />
      ) : (
        <button
          type="button"
          ref={setActivatorNodeRef}
          {...attributes}
          {...listeners}
          aria-label={`Move ${drink.name}`}
          className="cursor-grab touch-none rounded p-1 text-muted-foreground hover:text-foreground active:cursor-grabbing"
        >
          <GripVertical className="h-4 w-4" />
        </button>
      )}
      <Thumb item={drink} size={28} />
      <span className="min-w-0 flex-1 truncate">{drink.name}</span>
      {/* The stored flag, not `available`, which says whether the bottles are
          loaded to pour it tonight. This said "off menu" about a drink that
          was on the menu and merely out of gin. */}
      {!drink.on_menu && <span className="text-xs text-muted-foreground">off menu</span>}
    </div>
  );
}
