import { useState, useMemo, type ReactNode } from "react";
import Thumb from "@/components/Thumb";
import UnitBadge from "@/components/UnitBadge";
import { toast } from "sonner";
import { Trash2, Search, Tags, ChevronUp, ChevronDown, ChevronsUpDown } from "lucide-react";
import type { Drink } from "@/types";
import { bulkUpdateRecipes, bulkDeleteRecipes } from "@/api";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import {
  NOTHING_NARROWED,
  narrowDrinks,
  nextSort,
  sortDrinks,
  troubles,
  type Narrow,
  type Sort,
  type SortKey,
} from "@/lib/recipeTable";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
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

/**
 * The key for recipes in no section.
 *
 * Empty rather than the word on screen, because that word is the operator's to
 * choose and a bar may well have a curated section using it as well -- keyed
 * by name, those two would be one chip holding both. A section cannot be
 * called this: the server refuses a blank name.
 */
const UNFILED_KEY = "";

interface Props {
  drinks: Drink[];
  onChanged: () => Promise<unknown>;
  onEdit: (drink: Drink) => void;
}

/**
 * One column heading, which is also the control that sorts by it.
 *
 * `aria-sort` on the cell rather than a label on the button, because that is
 * the one a screen reader announces while reading the column, and a sorted
 * table that only says so visually is a table whose order came from nowhere.
 */
function Heading({
  column,
  sort,
  press,
  right,
  className = "",
  children,
}: {
  column: SortKey;
  sort: Sort | null;
  press: (key: SortKey) => void;
  right?: boolean;
  className?: string;
  children: ReactNode;
}) {
  const on = sort?.key === column ? sort : null;

  return (
    <th
      className={`p-2 font-medium ${right ? "text-right" : "text-left"} ${className}`}
      aria-sort={on ? (on.desc ? "descending" : "ascending") : "none"}
    >
      <button
        type="button"
        onClick={() => press(column)}
        className={`inline-flex items-center gap-1 rounded hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none ${
          on ? "" : "text-muted-foreground"
        }`}
      >
        {children}
        {/* Faint and always there, so a column that can be sorted looks like
            one before it has been. */}
        {on ? (
          on.desc ? (
            <ChevronDown className="h-3.5 w-3.5" />
          ) : (
            <ChevronUp className="h-3.5 w-3.5" />
          )
        ) : (
          <ChevronsUpDown className="h-3 w-3 opacity-40" />
        )}
      </button>
    </th>
  );
}

export default function RecipeBulkList({ drinks, onChanged, onEdit }: Props) {
  // What the bar calls the drinks in no section, which is the heading the menu
  // shows them under and the operator's to change.
  const { options: display } = useDisplayOptions();
  const unfiled = display.unfiled_label;
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [narrow, setNarrow] = useState<Narrow>(NOTHING_NARROWED);
  // Nothing, until somebody presses a heading: the order the machine sends is
  // the order these sit in on the menu, and that is worth being able to see.
  const [sort, setSort] = useState<Sort | null>(null);
  const [newStyle, setNewStyle] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const styles = useMemo(() => {
    const counts = new Map<string, number>();
    for (const d of drinks) {
      const s = d.style || UNFILED_KEY;
      counts.set(s, (counts.get(s) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  }, [drinks]);

  // Counted over everything rather than over what is shown, because these are
  // what somebody opens this screen to find: a nought beside "missing stock"
  // is the answer to the question, and hiding the chip would only mean asking
  // it again.
  const trouble = useMemo(() => troubles(drinks), [drinks]);

  const visible = useMemo(
    () => sortDrinks(narrowDrinks(drinks, narrow), sort),
    [drinks, narrow, sort]
  );

  const visibleIds = visible.map((d) => d.id);
  const allShown = visibleIds.length > 0 && visibleIds.every((id) => selected.has(id));

  const toggle = (id: number) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const toggleAllShown = () =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (allShown) visibleIds.forEach((id) => next.delete(id));
      else visibleIds.forEach((id) => next.add(id));
      return next;
    });

  const ids = [...selected];

  const press = (key: SortKey) => setSort((was) => nextSort(was, key));

  /**
   * A row flipped on or off the menu, until the list has been read back.
   *
   * The list is the parent's, and the write answers with a count rather than
   * the row, so there is nothing to put straight back into it. Without this the
   * switch stays where it was until the refetch lands, which on a switch reads
   * as a switch that does not work.
   */
  const [flipping, setFlipping] = useState<Map<number, boolean>>(new Map());
  const onMenu = (d: Drink) => flipping.get(d.id) ?? d.on_menu;

  const settle = (id: number) =>
    setFlipping((prev) => {
      const next = new Map(prev);
      next.delete(id);
      return next;
    });

  // No toast: the switch moving is the answer, and one per flip while going
  // down a list of eighty is a column of toasts nobody asked for. A refusal
  // still says so, because that is the case where the switch goes back.
  const setOnMenu = async (d: Drink, on: boolean) => {
    setFlipping((prev) => new Map(prev).set(d.id, on));
    try {
      await bulkUpdateRecipes([d.id], { available: on });
      await onChanged();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      settle(d.id);
    }
  };

  const run = async (label: string, fn: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await fn();
      await onChanged();
      setSelected(new Set());
      toast.success(label);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
      setConfirmDelete(false);
    }
  };

  const applyStyle = () =>
    run(
      `Filed ${ids.length} ${ids.length === 1 ? "recipe" : "recipes"} under “${
        newStyle.trim() || unfiled.toLowerCase()
      }”`,
      () => bulkUpdateRecipes(ids, { style: newStyle.trim() })
    );

  return (
    <div className="space-y-4">
      {/* filters */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            type="search"
            value={narrow.query}
            onChange={(e) => setNarrow((was) => ({ ...was, query: e.target.value }))}
            placeholder="Filter recipes"
            aria-label="Filter recipes"
            className="pl-9"
          />
        </div>
        <div className="flex flex-wrap gap-1">
          <Button
            size="sm"
            variant={narrow.style === null ? "secondary" : "ghost"}
            onClick={() => setNarrow((was) => ({ ...was, style: null }))}
          >
            All {drinks.length}
          </Button>
          {styles.map(([style, count]) => (
            <Button
              key={style}
              size="sm"
              variant={narrow.style === style ? "secondary" : "ghost"}
              onClick={() => setNarrow((was) => ({ ...was, style }))}
            >
              {style || unfiled} {count}
            </Button>
          ))}
        </div>
      </div>

      {/* The two questions this screen is opened to answer, next to their own
          answers. A section chip picks one of many and these two are each
          either asked or not, so they stay switched on beside it rather than
          replacing it: unpourable, within classics, is a fair question. */}
      <div className="flex flex-wrap gap-1">
        <Button
          size="sm"
          variant={narrow.missing ? "secondary" : "ghost"}
          aria-pressed={narrow.missing}
          onClick={() => setNarrow((was) => ({ ...was, missing: !was.missing }))}
        >
          Missing stock {trouble.missing}
        </Button>
        <Button
          size="sm"
          variant={narrow.offMenu ? "secondary" : "ghost"}
          aria-pressed={narrow.offMenu}
          onClick={() => setNarrow((was) => ({ ...was, offMenu: !was.offMenu }))}
        >
          Off menu {trouble.offMenu}
        </Button>
      </div>

      {/* actions, only once something is selected */}
      {ids.length > 0 && (
        <div className="sticky top-0 z-10 flex flex-wrap items-end gap-3 rounded-lg border bg-muted/80 p-3 backdrop-blur">
          <span className="text-sm font-medium">{ids.length} selected</span>
          <div className="flex items-end gap-2">
            <div className="space-y-1">
              <Label htmlFor="bulk-style" className="text-xs">
                Set style
              </Label>
              <Input
                id="bulk-style"
                value={newStyle}
                onChange={(e) => setNewStyle(e.target.value)}
                placeholder="other"
                className="h-8 w-[160px]"
              />
            </div>
            <Button size="sm" onClick={applyStyle} disabled={busy}>
              <Tags className="mr-1 h-3.5 w-3.5" />
              Apply
            </Button>
          </div>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() =>
                run(`${ids.length} put on the menu`, () =>
                  bulkUpdateRecipes(ids, { available: true })
                )
              }
            >
              On menu
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() =>
                run(`${ids.length} taken off the menu`, () =>
                  bulkUpdateRecipes(ids, { available: false })
                )
              }
            >
              Off menu
            </Button>
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              onClick={() => setConfirmDelete(true)}
            >
              <Trash2 className="mr-1 h-3.5 w-3.5" />
              Delete
            </Button>
          </div>
          <Button
            size="sm"
            variant="ghost"
            className="ml-auto"
            onClick={() => setSelected(new Set())}
          >
            Clear
          </Button>
        </div>
      )}

      {/* list */}
      <div className="bg-card overflow-hidden rounded-lg border">
        <table className="w-full text-sm">
          <thead className="border-b bg-muted/50">
            <tr>
              <th className="w-10 p-2">
                <input
                  type="checkbox"
                  checked={allShown}
                  onChange={toggleAllShown}
                  aria-label="Select all shown"
                  className="h-4 w-4 align-middle accent-primary"
                />
              </th>
              <Heading sort={sort} press={press} column="name">
                Name
              </Heading>
              <Heading sort={sort} press={press} column="style">
                Style
              </Heading>
              <Heading
                sort={sort}
                press={press}
                column="ingredients"
                right
                className="hidden sm:table-cell"
              >
                Ingredients
              </Heading>
              <Heading sort={sort} press={press} column="on_menu" right>
                On menu
              </Heading>
              <Heading sort={sort} press={press} column="available" right>
                Pourable
              </Heading>
            </tr>
          </thead>
          <tbody>
            {visible.map((d) => (
              <tr
                key={d.id}
                className={`border-b last:border-0 hover:bg-accent/50 ${
                  selected.has(d.id) ? "bg-accent/40" : ""
                }`}
              >
                <td className="p-2">
                  <input
                    type="checkbox"
                    checked={selected.has(d.id)}
                    onChange={() => toggle(d.id)}
                    aria-label={`Select ${d.name}`}
                    className="h-4 w-4 align-middle accent-primary"
                  />
                </td>
                <td className="p-2">
                  <button
                    className="flex items-center gap-2.5 text-left hover:underline"
                    onClick={() => onEdit(d)}
                  >
                    <Thumb item={d} size={32} />
                    <span className="min-w-0 truncate">{d.name}</span>
                    <UnitBadge ingredients={d.ingredients} />
                  </button>
                </td>
                <td className="p-2">
                  {d.style ? (
                    <Badge variant="secondary">{d.style}</Badge>
                  ) : (
                    <span className="text-muted-foreground">{unfiled}</span>
                  )}
                </td>
                <td className="hidden p-2 text-right tabular-nums sm:table-cell">
                  {d.ingredients.length}
                </td>
                {/* The one thing on this screen that is a decision rather
                    than a fact. Taking a drink off for the night is a switch
                    in the row, not a trip through the editor -- the column
                    said "hidden" and left you to work out where to change
                    it. Everything beside it is still what the machine
                    reports, and stays text. */}
                <td className="p-2 text-right">
                  <Switch
                    size="sm"
                    checked={onMenu(d)}
                    disabled={busy}
                    onCheckedChange={(v) => void setOnMenu(d, v)}
                    aria-label={`${d.name} on the menu`}
                  />
                </td>
                <td className="p-2 text-right">
                  {d.available ? (
                    <span className="text-muted-foreground">yes</span>
                  ) : (
                    <Badge variant="outline">missing stock</Badge>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {visible.length === 0 && (
          <p className="p-8 text-center text-sm text-muted-foreground">
            No recipes match that filter.
          </p>
        )}
      </div>

      <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              Delete {ids.length} {ids.length === 1 ? "recipe" : "recipes"}?
            </AlertDialogTitle>
            <AlertDialogDescription>
              Their ingredients and methods go too. Pour history is kept. This cannot be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Keep them</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => run(`Deleted ${ids.length}`, () => bulkDeleteRecipes(ids))}
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
