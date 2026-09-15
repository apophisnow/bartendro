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
import { ChevronDown, ChevronUp, GripVertical, Plus, Trash2 } from "lucide-react";
import type { Drink, DrinkStyle } from "@/types";
import { arrangeRecipes, deleteStyle, fetchStyles, saveStyles } from "@/api";
import { flattenMenu, planMove, reorderStyles, UNFILED_ID, type MenuRow } from "@/lib/menuOrder";
import Thumb from "@/components/Thumb";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

/**
 * The menu, as an order you arrange rather than one alphabetical order decides.
 *
 * Drinks drag; sections move by their own control. Nesting a drag inside a
 * drag -- picking up a heading and carrying its drinks with it -- is a lot of
 * machinery for a list that is two deep, and the arrows are easier to hit on a
 * touchscreen than a heading you must grab without catching a drink.
 */
export default function MenuArranger({
  drinks,
  onChanged,
}: {
  drinks: Drink[];
  /** Re-read the recipes after anything lands, so the rest of the page agrees. */
  onChanged: () => void;
}) {
  const [styles, setStyles] = useState<DrinkStyle[]>([]);
  const [dragging, setDragging] = useState<string | null>(null);
  const [adding, setAdding] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetchStyles()
      .then(setStyles)
      .catch((err) => toast.error((err as Error).message));
  }, []);

  const laidOut = useMemo(() => flattenMenu(styles, drinks), [styles, drinks]);

  // Held locally so a drop can be shown before the machine has agreed to it,
  // and replaced whenever the sections or recipes underneath it change.
  const [rows, setRows] = useState<MenuRow[]>(laidOut);
  const [shown, setShown] = useState(laidOut);
  if (laidOut !== shown) {
    setShown(laidOut);
    setRows(laidOut);
  }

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

  const commitStyles = async (next: DrinkStyle[], done?: string) => {
    const before = styles;
    setStyles(next);
    setBusy(true);
    try {
      setStyles(
        (await saveStyles(next.map(({ id, name, sort_order }) => ({ id, name, sort_order })))).map(
          (s) => ({ ...s, drinks: next.find((n) => n.id === s.id)?.drinks ?? 0 })
        )
      );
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
    const next = reorderStyles(styles, id, delta).map((s) => ({
      ...s,
      drinks: styles.find((o) => o.id === s.id)?.drinks ?? 0,
    }));
    if (next.map((s) => s.id).join() !== styles.map((s) => s.id).join()) commitStyles(next);
  };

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
    commitStyles(
      [...styles, { id: 0, name, sort_order: styles.length, drinks: 0 }],
      `${name} added`
    );
  };

  const order = styles.map((s) => s.id);
  const draggedDrink =
    dragging?.startsWith("drink:") && rows.find((r) => r.kind === "drink" && r.key === dragging);

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Drag a drink into a section, or up and down to set where it sits on the menu. Sections move
        with the arrows.
      </p>

      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        onDragStart={({ active }: DragStartEvent) => setDragging(String(active.id))}
        onDragEnd={handleDragEnd}
        onDragCancel={() => setDragging(null)}
      >
        <SortableContext items={rows.map((r) => r.key)} strategy={verticalListSortingStrategy}>
          <div className="space-y-1">
            {rows.map((row) =>
              row.kind === "style" ? (
                <StyleHeader
                  key={row.key}
                  id={row.key}
                  style={row.style}
                  count={row.count}
                  busy={busy}
                  first={row.style.id === order[0]}
                  last={row.style.id === order[order.length - 1]}
                  onMove={(delta) => move(row.style.id, delta)}
                  onRename={(name) =>
                    commitStyles(styles.map((s) => (s.id === row.style.id ? { ...s, name } : s)))
                  }
                  onRemove={() => remove(row.style.id, row.style.name)}
                />
              ) : (
                <DrinkRow
                  key={row.key}
                  id={row.key}
                  drink={drinks.find((d) => d.id === row.drink.id)}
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

      <div className="flex gap-2 pt-2">
        <Input
          value={adding}
          onChange={(e) => setAdding(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
          placeholder="New section"
          aria-label="New section name"
        />
        <Button variant="outline" onClick={add} disabled={!adding.trim() || busy}>
          <Plus className="mr-1 h-4 w-4" />
          Add
        </Button>
      </div>
    </div>
  );
}

function StyleHeader({
  id,
  style,
  count,
  busy,
  first,
  last,
  onMove,
  onRename,
  onRemove,
}: {
  id: string;
  style: { id: number; name: string };
  count: number;
  busy: boolean;
  first: boolean;
  last: boolean;
  onMove: (delta: number) => void;
  onRename: (name: string) => void;
  onRemove: () => void;
}) {
  const { setNodeRef } = useSortable({ id, disabled: true });
  const [name, setName] = useState(style.name);
  const [saved, setSaved] = useState(style.name);
  // Follow a rename that came from anywhere else, without fighting the typing.
  if (style.name !== saved) {
    setSaved(style.name);
    setName(style.name);
  }

  // Unfiled is where drinks live when they belong to no section. It is not a
  // section itself, so it cannot be renamed, moved or removed.
  const real = style.id !== UNFILED_ID;

  return (
    <div
      ref={setNodeRef}
      className="mt-4 flex items-center gap-2 border-y bg-foreground/[0.06] px-2 py-1.5 first:mt-0"
    >
      {real ? (
        <Input
          value={name}
          onChange={(e) => setName(e.target.value)}
          onBlur={() => name.trim() && name !== style.name && onRename(name.trim())}
          onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
          aria-label={`Name of the ${style.name} section`}
          className="h-8 max-w-56 border-transparent bg-transparent font-semibold tracking-wide uppercase shadow-none hover:border-input focus-visible:border-input"
        />
      ) : (
        <span className="px-3 text-sm font-semibold tracking-wide text-muted-foreground uppercase">
          {style.name}
        </span>
      )}

      <span className="text-xs tabular-nums text-muted-foreground">{count}</span>

      {real && (
        <span className="ml-auto flex items-center gap-0.5">
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8"
            disabled={busy || first}
            aria-label={`Move ${style.name} up`}
            onClick={() => onMove(-1)}
          >
            <ChevronUp className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8"
            disabled={busy || last}
            aria-label={`Move ${style.name} down`}
            onClick={() => onMove(1)}
          >
            <ChevronDown className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8"
            disabled={busy}
            aria-label={`Remove the ${style.name} section`}
            onClick={onRemove}
          >
            <Trash2 className="h-4 w-4" />
          </Button>
        </span>
      )}
    </div>
  );
}

function DrinkRow({ id, drink }: { id: string; drink?: Drink }) {
  const {
    attributes,
    listeners,
    setNodeRef,
    setActivatorNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id });

  if (!drink) return null;

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={`bg-card flex items-center gap-2 rounded-md border py-1.5 pr-3 pl-1 ${
        isDragging ? "opacity-40" : ""
      }`}
    >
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
      <Thumb item={drink} size={28} />
      <span className="min-w-0 flex-1 truncate">{drink.name}</span>
      {!drink.available && <span className="text-xs text-muted-foreground">off menu</span>}
    </div>
  );
}
