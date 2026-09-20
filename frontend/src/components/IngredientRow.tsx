import { CSS } from "@dnd-kit/utilities";
import { useSortable } from "@dnd-kit/sortable";
import { ChevronRight, GripVertical, Link2, Link2Off, Plus } from "lucide-react";
import Thumb from "@/components/Thumb";
import { Badge } from "@/components/ui/badge";
import { INDENT } from "@/lib/ingredientTree";
import { useUnits } from "@/hooks/useUnits";
import { INGREDIENT_CHARACTERS } from "@/types";
import type { Ingredient } from "@/types";

interface Props {
  item: Ingredient;
  depth: number;
  childCount: number;
  collapsed: boolean;
  open: boolean;
  /** This ingredient is in a dispenser right now. */
  loaded: boolean;
  parentName: string;
  selecting: boolean;
  selected: boolean;
  /** Suppressed while a search filter is on: a partial tree lies about depth. */
  draggable: boolean;
  onToggleCollapse: () => void;
  onOpen: () => void;
  onToggleSelect: () => void;
  onToggleEdge: () => void;
  onAddChild: () => void;
}

/**
 * One row of the ingredient tree.
 *
 * Only the handle starts a drag, so tapping anywhere else still opens the
 * editor -- a row that moves when you meant to open it is worse than one that
 * needs a deliberate grab.
 */
export default function IngredientRow({
  item,
  depth,
  childCount,
  collapsed,
  open,
  loaded,
  parentName,
  selecting,
  selected,
  draggable,
  onToggleCollapse,
  onOpen,
  onToggleSelect,
  onToggleEdge,
  onAddChild,
}: Props) {
  const units = useUnits();
  const {
    attributes,
    listeners,
    setNodeRef,
    setActivatorNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: item.id, disabled: !draggable });

  const severed = depth > 0 && item.can_substitute === false;

  return (
    <div
      ref={setNodeRef}
      style={{
        transform: CSS.Translate.toString(transform),
        transition,
        paddingLeft: depth * INDENT,
      }}
      className={isDragging ? "opacity-40" : undefined}
    >
      <div
        className={`flex items-center gap-2 rounded-md border py-1.5 pr-2 pl-1 transition-colors ${
          open ? "bg-accent" : "bg-card hover:bg-accent/60"
        } ${severed ? "border-dashed" : ""}`}
      >
        {draggable ? (
          <button
            type="button"
            ref={setActivatorNodeRef}
            {...attributes}
            {...listeners}
            aria-label={`Move ${item.name}`}
            className="cursor-grab touch-none rounded p-1 text-muted-foreground hover:text-foreground active:cursor-grabbing"
          >
            <GripVertical className="h-4 w-4" />
          </button>
        ) : (
          <span className="w-6" />
        )}

        {selecting && (
          <input
            type="checkbox"
            checked={selected}
            onChange={onToggleSelect}
            aria-label={`Select ${item.name}`}
            className="h-4 w-4 shrink-0 accent-primary"
          />
        )}

        {childCount > 0 ? (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? `Show what is in ${item.name}` : `Hide what is in ${item.name}`}
            aria-expanded={!collapsed}
            className="rounded p-0.5 text-muted-foreground hover:text-foreground"
          >
            <ChevronRight
              className={`h-4 w-4 transition-transform ${collapsed ? "" : "rotate-90"}`}
            />
          </button>
        ) : (
          <span className="w-5" />
        )}

        <button
          type="button"
          onClick={onOpen}
          aria-expanded={open}
          className="flex min-w-0 flex-1 items-center gap-2.5 text-left"
        >
          <Thumb item={item} size={32} />
          <span className="min-w-0 truncate">
            <span className="font-medium">{item.name}</span>
            {item.brand && (
              <span className="ml-1.5 text-sm text-muted-foreground">({item.brand})</span>
            )}
            {childCount > 0 && (
              <span className="ml-1.5 text-xs text-muted-foreground">{childCount}</span>
            )}
          </span>
        </button>

        <span className="flex shrink-0 items-center gap-1.5">
          {loaded && (
            <span
              title="Loaded in a dispenser"
              aria-label="Loaded in a dispenser"
              className="h-2 w-2 rounded-full bg-emerald-500"
            />
          )}
          {depth > 0 && (
            // The substitution rule lives on the line between this row and the
            // one holding it, so it is toggled there rather than buried in the
            // editor.
            <button
              type="button"
              onClick={onToggleEdge}
              title={
                severed
                  ? `Will not be poured when a recipe asks for ${parentName}`
                  : `May be poured when a recipe asks for ${parentName}`
              }
              aria-label={`${severed ? "Allow" : "Block"} ${item.name} as a substitute for ${parentName}`}
              className={`rounded p-1 ${
                severed
                  ? "text-amber-600 dark:text-amber-500"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {severed ? <Link2Off className="h-3.5 w-3.5" /> : <Link2 className="h-3.5 w-3.5" />}
            </button>
          )}
          {item.abv > 0 && (
            <span className="hidden text-sm text-muted-foreground sm:inline">{item.abv}%</span>
          )}
          {/* What a standard measure of it costs, rather than the price per
              millilitre -- nobody can picture a price per millilitre. */}
          {item.priced && (
            <span
              className="hidden text-sm tabular-nums text-muted-foreground sm:inline"
              title={`${units.money(item.bottle_cost)} for ${units.volume(item.bottle_ml)}`}
            >
              {units.money(item.cost_per_ml * 44)}
            </span>
          )}
          {/* Filing something new is the common reason to be looking at a row,
              so it starts here rather than at the top of the page followed by
              a drag back down. */}
          <button
            type="button"
            onClick={onAddChild}
            title={`Add an ingredient inside ${item.name}`}
            aria-label={`Add an ingredient inside ${item.name}`}
            className="rounded p-1 text-muted-foreground hover:text-foreground"
          >
            <Plus className="h-3.5 w-3.5" />
          </button>
          {/* The fallback covers a retired number -- Alcohol, before it
              stopped being a flavour -- on a database the migration has not
              reached. "None" is what such a row now means: a bottle the
              sweetness control is not to reach for. */}
          <Badge variant="secondary" className="hidden sm:inline-flex">
            {INGREDIENT_CHARACTERS[item.character] || "None"}
          </Badge>
        </span>
      </div>
    </div>
  );
}
