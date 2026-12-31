import { IngredientHealth } from "@/components/IngredientHealth";
import { fetchDrinks } from "@/api";
import type { Drink } from "@/types";
import { useState, useEffect, useMemo, useCallback } from "react";
import { toast } from "sonner";
import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragMoveEvent,
  type DragOverEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { usePressSensor } from "@/hooks/usePressSensor";
import {
  SortableContext,
  sortableKeyboardCoordinates,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { Search, X, Plus } from "lucide-react";
import type { Ingredient, IngredientComponent, ShareMode } from "@/types";
import {
  fetchIngredients,
  fetchDispensers,
  saveIngredient,
  saveIngredientComponents,
  saveIngredientsBulk,
  ingredientImageFromUrl,
  uploadIngredientImage,
  removeIngredientImage,
} from "@/api";
import {
  EMPTY_INGREDIENT,
  INDENT,
  ROOT,
  applyMoves,
  buildMoves,
  childOf,
  childrenOf,
  descendantIds,
  flatten,
  matching,
  pathOf,
  project,
  reparentOrphans,
  resolvedPour,
  type BulkRow,
} from "@/lib/ingredientTree";
import IngredientRow from "@/components/IngredientRow";
import TidyNamesPanel from "@/components/TidyNamesPanel";
import { TYPE_GARNISH, INGREDIENT_CHARACTERS, INGREDIENT_TYPES } from "@/types";
import NumberInput from "@/components/NumberInput";
import { proposeTidy } from "@/lib/tidyNames";
import ImagePicker from "@/components/ImagePicker";
import Thumb from "@/components/Thumb";
import { SwitchRow } from "@/components/OptionRows";
import { useUnits } from "@/hooks/useUnits";
import VolumeInput from "@/components/VolumeInput";
import { Button } from "@/components/ui/button";
import { Input, FIELD_CLASS } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";
import { cn } from "@/lib/utils";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

const COLLAPSED_KEY = "barbot.ingredientTree.collapsed";

/** Collapse state is a convenience, so a browser that refuses storage is fine. */
function readCollapsed(): Set<number> {
  try {
    const raw = localStorage.getItem(COLLAPSED_KEY);
    return new Set<number>(raw ? JSON.parse(raw) : []);
  } catch {
    return new Set<number>();
  }
}

export default function IngredientsPage() {
  const [list, setList] = useState<Ingredient[]>([]);
  const [loaded, setLoaded] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(true);
  const [collapsed, setCollapsed] = useState<Set<number>>(readCollapsed);
  const [query, setQuery] = useState("");
  const [selecting, setSelecting] = useState(false);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [editing, setEditing] = useState<Partial<Ingredient> | null>(null);
  const [saving, setSaving] = useState(false);
  const [tidying, setTidying] = useState(false);

  const [activeId, setActiveId] = useState<number | null>(null);
  const [overId, setOverId] = useState<number | null>(null);
  const [offsetX, setOffsetX] = useState(0);

  const [recipes, setRecipes] = useState<Drink[]>([]);
  const load = () => {
    fetchDrinks({ all: true })
      .then(setRecipes)
      .catch(() => toast.error("Unable to check recipe impact"));
    Promise.all([
      fetchIngredients(),
      // Which bottles are plumbed right now is the fact you are hunting when
      // you open this page, so it is worth a second request.
      fetchDispensers().catch(() => []),
    ])
      .then(([ingredients, dispensers]) => {
        setList(reparentOrphans(ingredients));
        setLoaded(new Set(dispensers.map((d) => d.ingredient_id).filter(Boolean)));
      })
      .catch((err) => toast.error((err as Error).message))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  // Not while a row is being edited, and not mid-drag: the tree reordering
  // itself under a dragged row would drop it somewhere nobody chose.
  useLiveRefresh(load, !editing && activeId === null);

  useEffect(() => {
    try {
      localStorage.setItem(COLLAPSED_KEY, JSON.stringify([...collapsed]));
    } catch {
      // Not worth telling anyone about.
    }
  }, [collapsed]);

  const searching = query.trim().length > 0;
  const visible = useMemo(
    () => (searching ? matching(list, query) : null),
    [searching, list, query]
  );

  const hidden = useMemo(
    () => (activeId ? descendantIds(list, activeId) : undefined),
    [activeId, list]
  );

  // While searching the tree is partial, so everything is shown open: a
  // collapsed branch that holds the only match would look like no match at all.
  const flat = useMemo(
    () =>
      flatten(list, searching ? new Set<number>() : collapsed, {
        skip: hidden,
        only: visible ?? undefined,
      }),
    [list, collapsed, searching, hidden, visible]
  );

  const projected = useMemo(
    () => (activeId && overId ? project(flat, activeId, overId, offsetX, INDENT) : null),
    [activeId, overId, flat, offsetX]
  );

  const byId = useMemo(() => new Map(list.map((i) => [i.id, i])), [list]);
  const dragged = activeId ? byId.get(activeId) : null;

  const sensors = useSensors(
    // A few pixels of slop, or every tap on the handle would start a drag.
    usePressSensor(),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  );

  /** Write structural changes, showing them immediately and undoing them if the machine refuses. */
  const commit = useCallback(
    async (rows: BulkRow[], done?: string) => {
      if (rows.length === 0) return true;
      const before = list;

      // An open editor holds its own copy, so a drag or a cut edge has to reach
      // it too -- otherwise the next Save would write the stale structure back
      // and silently undo the move.
      const sync = (source: Ingredient[]) =>
        setEditing((e) => {
          const fresh = e?.id ? source.find((i) => i.id === e.id) : undefined;
          return fresh
            ? {
                ...e,
                parent_id: fresh.parent_id,
                substitute_rank: fresh.substitute_rank,
                can_substitute: fresh.can_substitute,
              }
            : e;
        });

      const after = applyMoves(list, rows);
      const ids = new Set(
        rows.flatMap((row) => [row.id, byId.get(row.id)?.parent_id, row.parent_id])
      );
      for (const id of ids) {
        const parent = id && byId.get(id)?.parent_id;
        if (parent) ids.add(parent);
      }
      const affected = recipes.filter((d) =>
        d.ingredients.some(
          (l) =>
            ids.has(l.ingredient_id) ||
            l.choice?.guest_alternatives?.some((k) => ids.has(k)) ||
            l.choice?.alternatives?.some((k) => ids.has(k)) ||
            (!!l.choice?.preferred && ids.has(l.choice.preferred))
        )
      );
      if (
        affected.length &&
        !confirm(
          "Review recipes that may be affected by this change (" +
            affected.length +
            ")\n" +
            affected.map((d) => d.name).join(", ") +
            "\n\nApply changes?"
        )
      )
        return false;
      setList(after);
      sync(after);

      try {
        await saveIngredientsBulk(rows);
        if (done) toast.success(done);
        return true;
      } catch (err) {
        setList(before);
        sync(before);
        toast.error((err as Error).message);
        return false;
      }
    },
    [list, recipes, byId]
  );

  const handleDragEnd = (event: DragEndEvent) => {
    const plan = projected;
    const active = activeId;
    setActiveId(null);
    setOverId(null);
    setOffsetX(0);
    if (!active || !plan || !event.over) return;

    const rows = buildMoves(list, active, plan.parentId, plan.afterId);
    const name = byId.get(active)?.name ?? "It";
    const under = plan.parentId ? byId.get(plan.parentId)?.name : null;

    commit(rows, under ? `${name} filed under ${under}` : `${name} moved to the top level`);
  };

  const toggleEdge = (item: Ingredient) => {
    const parent = item.parent_id ? byId.get(item.parent_id) : null;
    const next = item.can_substitute === false;
    commit(
      [{ id: item.id, can_substitute: next }],
      next
        ? `${item.name} may stand in for ${parent?.name ?? "its category"}`
        : `${item.name} will not stand in for ${parent?.name ?? "its category"}`
    );
  };

  /** Move rows to the end of a category's children, in one write. */
  const fileUnder = async (ids: number[], parentId: number) => {
    let working = list;
    const merged = new Map<number, BulkRow>();

    for (const id of ids) {
      if (id === parentId || descendantIds(working, id).has(parentId)) {
        toast.error(`${byId.get(id)?.name} cannot go inside something it already holds`);
        return;
      }
      const siblings = childrenOf(working, parentId).filter((i) => i.id !== id);
      const afterId = siblings.length ? siblings[siblings.length - 1].id : ROOT;
      const rows = buildMoves(working, id, parentId, afterId);
      working = applyMoves(working, rows);
      for (const row of rows) merged.set(row.id, { ...merged.get(row.id), ...row });
    }

    const target = parentId ? byId.get(parentId)?.name : "the top level";
    await commit([...merged.values()], `${ids.length} filed under ${target}`);
    setSelected(new Set());
    setSelecting(false);
  };

  /**
   * Start a new ingredient already filed under `parent`.
   *
   * Adding from the top of the page and then dragging the result back down to
   * where it belongs is two acts for one intention, and the drag gets longer
   * the bigger the tree gets.
   */
  const addChild = (parent: Ingredient) => {
    // A new child in a shut branch would be written somewhere invisible.
    setCollapsed((prev) => {
      const next = new Set(prev);
      next.delete(parent.id);
      return next;
    });
    // Seeded from the category it is going into -- see `childOf` for what
    // comes down and what deliberately does not.
    setEditing(childOf(parent));
  };

  // Recomputed from the tree, so applying some of them and re-opening offers
  // only what is still untidy.
  const proposals = useMemo(() => proposeTidy(list), [list]);

  const createCategory = async (name: string) => {
    const { id } = await saveIngredient({ ...EMPTY_INGREDIENT, name });
    return id;
  };

  // The whole ingredient goes back, not just the fields that changed: the save
  // endpoint treats an absent brand or description as an empty one.
  const applyRow = async (item: Ingredient, name: string, brand: string, parentId: number) => {
    await saveIngredient({ ...item, name, brand, parent_id: parentId });
  };

  const handleSave = async () => {
    if (!editing || !editing.name?.trim()) {
      toast.error("Name is required");
      return;
    }
    setSaving(true);
    try {
      const { id } = await saveIngredient(editing);
      // The recipe is its own write: the shares only mean anything together,
      // so they are replaced wholesale rather than merged into the row.
      if (editing.components || editing.id) {
        await saveIngredientComponents(
          id,
          (editing.components ?? []).map(({ component_id, parts, share_group, share_mode }) => ({
            component_id,
            parts,
            share_group,
            share_mode,
          }))
        );
      }
      toast.success("Saved");
      setEditing(null);
      load();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const toggleCollapse = (id: number) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  const allCategoryIds = useMemo(
    () => list.filter((i) => childrenOf(list, i.id).length > 0).map((i) => i.id),
    [list]
  );

  if (loading) {
    return <Waiting />;
  }

  return (
    <PageShell title="Ingredients" width="wide">
      <IngredientHealth list={list} loaded={loaded} drinks={recipes} refresh={load} />
      <p className="text-center text-sm text-muted-foreground">
        Drag a bottle onto a category to file it there, or up and down to set which one gets reached
        for first. Recipes can use approved products beneath a category unless the recipe requires
        an exact match.
      </p>

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-40 flex-1">
          <Search className="absolute top-1/2 left-2.5 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search"
            className="pl-8"
          />
          {searching && (
            <button
              type="button"
              onClick={() => setQuery("")}
              aria-label="Clear search"
              className="absolute top-1/2 right-2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
        <Button
          variant="outline"
          onClick={() => setCollapsed((prev) => (prev.size ? new Set() : new Set(allCategoryIds)))}
        >
          {collapsed.size ? "Expand all" : "Collapse all"}
        </Button>
        <Button
          variant={selecting ? "secondary" : "outline"}
          onClick={() => {
            setSelecting((v) => !v);
            setSelected(new Set());
          }}
        >
          {selecting ? "Done" : "Select"}
        </Button>
        {proposals.length > 0 && (
          <Button variant="outline" onClick={() => setTidying((v) => !v)}>
            Tidy names ({proposals.filter((p) => !p.trimOnly).length})
          </Button>
        )}
        <Button
          onClick={() =>
            editing && !editing.id ? setEditing(null) : setEditing({ ...EMPTY_INGREDIENT })
          }
        >
          Add
        </Button>
      </div>

      {tidying && proposals.length > 0 && (
        <TidyNamesPanel
          list={list}
          proposals={proposals}
          onClose={() => setTidying(false)}
          onCreateCategory={createCategory}
          onApplyRow={applyRow}
          onDone={() => {
            setTidying(false);
            load();
          }}
        />
      )}

      {editing && !editing.id && !editing.parent_id && (
        <NewIngredient
          editing={editing}
          setEditing={setEditing}
          saving={saving}
          onSave={handleSave}
        />
      )}

      {selecting && selected.size > 0 && (
        <div className="flex flex-wrap items-center gap-2 rounded-md border bg-muted px-3 py-2">
          <span className="text-sm font-medium">{selected.size} selected</span>
          <select
            className={`${FIELD_CLASS} ml-auto w-auto`}
            value=""
            onChange={(e) => {
              const parentId = Number(e.target.value);
              if (!Number.isNaN(parentId)) fileUnder([...selected], parentId);
            }}
          >
            <option value="">File under...</option>
            <option value={ROOT}>Top level</option>
            <ParentOptions list={list} exclude={selected} />
          </select>
          <Button variant="ghost" onClick={() => setSelected(new Set())}>
            Clear
          </Button>
        </div>
      )}

      {searching && (
        <p className="text-xs text-muted-foreground">
          Showing matches and what holds them. Clear the search to move rows around.
        </p>
      )}

      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        onDragStart={({ active }: DragStartEvent) => {
          setActiveId(Number(active.id));
          setOverId(Number(active.id));
        }}
        onDragMove={({ delta }: DragMoveEvent) => setOffsetX(delta.x)}
        onDragOver={({ over }: DragOverEvent) => setOverId(over ? Number(over.id) : null)}
        onDragEnd={handleDragEnd}
        onDragCancel={() => {
          setActiveId(null);
          setOverId(null);
          setOffsetX(0);
        }}
      >
        <SortableContext items={flat.map((n) => n.id)} strategy={verticalListSortingStrategy}>
          <div className="space-y-1">
            {flat.map((node) => {
              const open = editing?.id === node.id;
              // Mid-drag the row follows the pointer's depth, so the tree shows
              // where it would land rather than where it came from.
              const depth = node.id === activeId && projected ? projected.depth : node.depth;
              const parent = node.parentId ? byId.get(node.parentId) : null;

              return (
                <div key={node.id}>
                  <IngredientRow
                    item={node.item}
                    depth={depth}
                    childCount={node.childCount}
                    collapsed={collapsed.has(node.id)}
                    open={open}
                    loaded={loaded.has(node.id)}
                    parentName={parent?.name ?? ""}
                    selecting={selecting}
                    selected={selected.has(node.id)}
                    draggable={!searching && !selecting}
                    onToggleCollapse={() => toggleCollapse(node.id)}
                    onOpen={() => setEditing(open ? null : { ...node.item })}
                    onToggleSelect={() =>
                      setSelected((prev) => {
                        const next = new Set(prev);
                        if (!next.delete(node.id)) next.add(node.id);
                        return next;
                      })
                    }
                    onToggleEdge={() => toggleEdge(node.item)}
                    onAddChild={() => addChild(node.item)}
                  />

                  {/* A new child appears where it will live, one step in from
                      the row that will hold it. */}
                  {editing && !editing.id && editing.parent_id === node.id && (
                    <div style={{ marginLeft: (node.depth + 1) * INDENT }} className="mt-1">
                      <NewIngredient
                        editing={editing}
                        setEditing={setEditing}
                        saving={saving}
                        onSave={handleSave}
                        inside={node.item.name}
                      />
                    </div>
                  )}

                  {open && editing && (
                    <div
                      className="mt-1 space-y-4 rounded-md border bg-muted px-3 py-4"
                      style={{ marginLeft: depth * INDENT }}
                    >
                      <Editor
                        list={list}
                        loaded={loaded}
                        editing={editing}
                        setEditing={setEditing}
                        onFileUnder={(parentId) => fileUnder([node.id], parentId)}
                      />
                      <div className="flex justify-end gap-2 pt-2">
                        <Button variant="ghost" onClick={() => setEditing(null)}>
                          Cancel
                        </Button>
                        <Button onClick={handleSave} disabled={saving}>
                          {saving ? "Saving..." : "Save"}
                        </Button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </SortableContext>

        <DragOverlay>
          {dragged && (
            <div className="flex items-center gap-2 rounded-md border bg-background px-3 py-1.5 shadow-lg">
              <Thumb item={dragged} size={32} />
              <span className="font-medium">{dragged.name}</span>
            </div>
          )}
        </DragOverlay>
      </DndContext>

      {flat.length === 0 && (
        <p className="pt-4 text-center text-muted-foreground">
          {searching ? "Nothing matches that." : "No ingredients yet."}
        </p>
      )}
    </PageShell>
  );
}

/**
 * The form for an ingredient that does not exist yet.
 *
 * Deliberately only the plain fields: pictures and substitution rules need an
 * id to attach to, and asking for them before the thing exists would make
 * creating one feel heavier than it is.
 */
function NewIngredient({
  editing,
  setEditing,
  saving,
  onSave,
  inside,
}: {
  editing: Partial<Ingredient>;
  setEditing: React.Dispatch<React.SetStateAction<Partial<Ingredient> | null>>;
  saving: boolean;
  onSave: () => void;
  /** The category it is being filed under, when it is being filed under one. */
  inside?: string;
}) {
  return (
    <div className="space-y-4 rounded-md border bg-muted px-3 py-4">
      <div className="font-medium">{inside ? `New ingredient in ${inside}` : "New ingredient"}</div>
      <p className="text-sm text-muted-foreground">
        Save it first, then you can add pictures and substitution rules.
      </p>
      <IngredientFields editing={editing} setEditing={setEditing} autoFocus />
      <div className="flex justify-end gap-2 pt-2">
        <Button variant="ghost" onClick={() => setEditing(null)}>
          Cancel
        </Button>
        <Button onClick={onSave} disabled={saving}>
          {saving ? "Saving..." : "Save"}
        </Button>
      </div>
    </div>
  );
}

/**
 * Everywhere a row could be filed, labelled with its full path.
 *
 * Every ingredient, not some marked subset: any of them can hold others. What
 * is excluded is only what would make a loop -- a row cannot go inside itself
 * or inside anything already inside it.
 */
function ParentOptions({ list, exclude }: { list: Ingredient[]; exclude: Set<number> }) {
  const barred = new Set(exclude);
  for (const id of exclude) for (const d of descendantIds(list, id)) barred.add(d);

  const options = list
    .filter((i) => !barred.has(i.id))
    .map((i) => ({ id: i.id, label: [...pathOf(list, i.id), i].map((n) => n.name).join(" / ") }))
    .sort((a, b) => a.label.localeCompare(b.label));

  return (
    <>
      {options.map((o) => (
        <option key={o.id} value={o.id}>
          {o.label}
        </option>
      ))}
    </>
  );
}

/** The editor body: plain fields, pictures, and what the rules actually do. */
function Editor({
  list,
  loaded,
  editing,
  setEditing,
  onFileUnder,
}: {
  list: Ingredient[];
  loaded: Set<number>;
  editing: Partial<Ingredient>;
  setEditing: React.Dispatch<React.SetStateAction<Partial<Ingredient> | null>>;
  onFileUnder: (parentId: number) => void;
}) {
  const id = editing.id ?? 0;
  const path = pathOf(list, id);
  const parent = editing.parent_id ? list.find((i) => i.id === editing.parent_id) : null;
  const children = childrenOf(list, id);
  const pours = resolvedPour(list, id, loaded);
  const severed = editing.can_substitute === false;

  return (
    <>
      {path.length > 0 && (
        <p className="text-xs text-muted-foreground">
          {path.map((n) => n.name).join(" / ")} /{" "}
          <span className="text-foreground">{editing.name}</span>
        </p>
      )}

      <IngredientFields editing={editing} setEditing={setEditing} />

      <div className="space-y-2">
        <span className="text-sm font-medium">Pictures</span>
        {id ? (
          <ImagePicker
            light={editing.image_light || ""}
            dark={editing.image_dark || ""}
            onUpload={(file, mode, original) => uploadIngredientImage(id, file, mode, original)}
            onFromUrl={(url, mode) => ingredientImageFromUrl(id, url, mode)}
            onRemove={(mode) => removeIngredientImage(id, mode)}
            onChange={(mode, url) =>
              setEditing((e) =>
                e ? { ...e, [mode === "dark" ? "image_dark" : "image_light"]: url } : e
              )
            }
          />
        ) : (
          <p className="text-sm text-muted-foreground">
            Save the ingredient first, then add pictures.
          </p>
        )}
      </div>

      <Separator />

      {/* Dragging is the quick way; this is the way that works on a phone. */}
      <div className="space-y-2">
        <Label htmlFor="ing-parent">Filed under</Label>
        <select
          id="ing-parent"
          className={FIELD_CLASS}
          value={editing.parent_id ?? ROOT}
          onChange={(e) => onFileUnder(Number(e.target.value))}
        >
          <option value={ROOT}>Nothing -- top level</option>
          <ParentOptions list={list} exclude={new Set([id])} />
        </select>
      </div>

      {/* What the flags above actually do, on this machine, right now. A rule
          nobody can see the effect of is a rule nobody will set correctly. */}
      <div className="space-y-1.5 rounded-md border bg-background px-3 py-2.5 text-sm">
        <p>
          A recipe asking for <span className="font-medium">{editing.name}</span>{" "}
          {pours ? (
            <>
              pours <span className="font-medium">{pours.name}</span>
              {pours.id !== id && <span className="text-muted-foreground"> (loaded)</span>}
            </>
          ) : (
            <span className="text-muted-foreground">
              cannot be made -- nothing under it is loaded
            </span>
          )}
          .
        </p>
        {parent && (
          <p className={severed ? "text-amber-600 dark:text-amber-500" : "text-muted-foreground"}>
            A recipe asking for <span className="font-medium">{parent.name}</span>{" "}
            {severed ? "will not" : "may"} pour this
            {severed && children.length > 0 && ", nor anything filed under it"}.
          </p>
        )}
      </div>

      {parent && (
        <SwitchRow
          label={`May stand in for ${parent.name}`}
          hint={`Turn off when this is a narrower thing than ${parent.name} -- a citrus vodka is a vodka, but a recipe asking for plain vodka did not ask for the flavour.`}
          checked={!severed}
          onChange={(v) => setEditing({ ...editing, can_substitute: v })}
        />
      )}

      <SwitchRow
        label="Never offer as a shot"
        hint="For a bottle no rule catches. Recipes are unaffected."
        checked={editing.exclude_from_shots === true}
        onChange={(v) => setEditing({ ...editing, exclude_from_shots: v })}
      />

      <Separator />

      <MixEditor
        list={list}
        self={id}
        components={editing.components ?? []}
        onChange={(components) => setEditing({ ...editing, components })}
      />

      {children.length > 0 && (
        <div className="space-y-1">
          <span className="text-sm font-medium">Filed under this</span>
          <div className="flex flex-wrap gap-1.5">
            {children.map((c) => (
              <Badge
                key={c.id}
                variant={c.can_substitute === false ? "outline" : "secondary"}
                className="font-normal"
              >
                {c.name}
                {loaded.has(c.id) && <span className="ml-1 text-emerald-500">&bull;</span>}
              </Badge>
            ))}
          </div>
        </div>
      )}
    </>
  );
}

/**
 * What an ingredient is made from, when it is made rather than poured.
 *
 * An ingredient with a recipe here is a mix: sweet and sour is two parts
 * simple syrup to two parts citrus, and a bar holding those can make it in the
 * glass. Written once, so every recipe that asks for it benefits.
 *
 * Shares, not amounts. What a drink asks for sets the volume; these only say
 * how it divides.
 */
function MixEditor({
  list,
  self,
  components,
  onChange,
}: {
  list: Ingredient[];
  self: number;
  components: IngredientComponent[];
  onChange: (components: IngredientComponent[]) => void;
}) {
  const byId = new Map(list.map((i) => [i.id, i]));
  const total = components.reduce((sum, c) => sum + (c.parts || 0), 0);

  const set = (index: number, patch: Partial<IngredientComponent>) =>
    onChange(components.map((c, i) => (i === index ? { ...c, ...patch } : c)));

  // Alternatives sit together; everything else stands alone. In written order,
  // so the recipe reads the way it was typed.
  const blocks: number[][] = [];
  const where = new Map<number, number>();
  components.forEach((component, index) => {
    const group = component.share_group || 0;
    if (group && where.has(group)) {
      blocks[where.get(group)!].push(index);
      return;
    }
    if (group) where.set(group, blocks.length);
    blocks.push([index]);
  });

  const nextGroup = () => Math.max(0, ...components.map((c) => c.share_group || 0)) + 1;

  const addAlternative = (index: number) => {
    const group = components[index].share_group || nextGroup();
    const mode = components[index].share_mode || "and_or";
    const next = components.map((c, i) =>
      i === index ? { ...c, share_group: group, share_mode: mode } : c
    );
    next.splice(index + 1, 0, {
      component_id: 0,
      parts: components[index].parts,
      share_group: group,
      share_mode: mode,
      sequence: next.length,
    });
    onChange(next);
  };

  /** One group's rows all carry the mode, so they all change together. */
  const setMode = (group: number, share_mode: ShareMode) =>
    onChange(components.map((c) => (c.share_group === group ? { ...c, share_mode } : c)));

  return (
    <div className="space-y-2">
      <div>
        <span className="text-sm font-medium">Made from</span>
        <p className="pt-0.5 text-xs text-muted-foreground">
          Leave empty for something poured from a bottle. Fill it in and this becomes a mix: when no
          bottle of it is loaded, it is made from these instead, in these proportions.
        </p>
      </div>

      {blocks.map((block, b) => (
        <div key={b} className="space-y-2 rounded-md border bg-background px-3 py-2">
          {block.map((index, position) => {
            const component = components[index];
            const item = byId.get(component.component_id);
            return (
              <div key={index} className="space-y-1">
                {/* The operator the group is actually set to, not a word
                    that used to be the only choice. */}
                {position > 0 && (
                  <div className="text-xs font-medium text-muted-foreground">
                    {shareModeLabel(components[block[0]].share_mode)}
                  </div>
                )}
                <div className="flex flex-wrap items-center gap-2">
                  <ParentSelect
                    list={list}
                    exclude={self}
                    value={component.component_id}
                    onChange={(component_id) => set(index, { component_id })}
                  />
                  <input
                    type="number"
                    min={0.25}
                    step={0.25}
                    value={component.parts}
                    aria-label={`Share of ${item?.name ?? "this component"}`}
                    onChange={(e) => set(index, { parts: Number(e.target.value) })}
                    className={cn(FIELD_CLASS, "w-20 px-2 text-right")}
                  />
                  <span className="text-xs text-muted-foreground">
                    {total > 0 ? `${Math.round((component.parts / total) * 100)}%` : "parts"}
                  </span>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${item?.name ?? "component"}`}
                    onClick={() => onChange(components.filter((_, i) => i !== index))}
                  >
                    <X className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            );
          })}

          <Button
            variant="ghost"
            size="sm"
            className="h-7 text-xs"
            onClick={() => addAlternative(block[block.length - 1])}
          >
            <Plus className="mr-1 h-3 w-3" />
            Add another to this group
          </Button>

          {block.length > 1 && (
            <ShareModePicker
              mode={components[block[0]].share_mode || "and_or"}
              onChange={(mode) => setMode(components[block[0]].share_group, mode)}
            />
          )}
        </div>
      ))}

      <Button
        variant="outline"
        size="sm"
        onClick={() =>
          onChange([
            ...components,
            {
              component_id: 0,
              parts: 1,
              share_group: 0,
              share_mode: "and",
              sequence: components.length,
            },
          ])
        }
      >
        <Plus className="mr-1 h-3.5 w-3.5" />
        Add a component
      </Button>
    </div>
  );
}

/**
 * How a group of components relates: and, or, or both.
 *
 * Spelled out rather than left to a word: "lemon or lime" means three
 * different drinks depending on which one is meant, and the difference shows
 * up in the glass rather than in the editor.
 */
/** The word that goes between two rows of a group, and on its button. */
function shareModeLabel(mode: ShareMode | undefined): string {
  return (SHARE_MODES.find((o) => o.value === mode) ?? SHARE_MODES[2]).label;
}

const SHARE_MODES: { value: ShareMode; label: string; detail: string }[] = [
  {
    value: "and",
    label: "and",
    detail: "All of them. Any one missing and the mix cannot be made.",
  },
  {
    value: "or",
    label: "or",
    detail: "The first one loaded, at its own share. The rest are fallbacks.",
  },
  {
    value: "and_or",
    label: "and / or",
    detail:
      "Whichever are loaded, sharing between them. A missing one leaves its share to the others.",
  },
];

function ShareModePicker({
  mode,
  onChange,
}: {
  mode: ShareMode;
  onChange: (mode: ShareMode) => void;
}) {
  const chosen = SHARE_MODES.find((o) => o.value === mode) ?? SHARE_MODES[2];

  return (
    <div className="space-y-1 pt-1">
      <div className="bg-card flex gap-1 rounded-md border p-1">
        {SHARE_MODES.map((option) => (
          <button
            key={option.value}
            type="button"
            onClick={() => onChange(option.value)}
            className={`min-h-8 flex-1 rounded px-2 text-xs transition-colors ${
              option.value === mode
                ? "bg-secondary font-medium text-secondary-foreground"
                : "text-muted-foreground hover:bg-accent"
            }`}
          >
            {option.label}
          </button>
        ))}
      </div>
      <p className="text-xs text-muted-foreground">{chosen.detail}</p>
    </div>
  );
}

/** Any ingredient but this one, labelled with its full path. */
function ParentSelect({
  list,
  exclude,
  value,
  onChange,
}: {
  list: Ingredient[];
  exclude: number;
  value: number;
  onChange: (id: number) => void;
}) {
  return (
    <select
      className={`${FIELD_CLASS} min-w-40 flex-1`}
      value={value}
      aria-label="Component"
      onChange={(e) => onChange(Number(e.target.value))}
    >
      <option value={0}>-- Choose --</option>
      <ParentOptions list={list} exclude={new Set([exclude])} />
    </select>
  );
}

/** The plain text fields, shared by the inline editor and the new-ingredient panel. */
function IngredientFields({
  editing,
  setEditing,
  autoFocus,
}: {
  editing: Partial<Ingredient>;
  setEditing: React.Dispatch<React.SetStateAction<Partial<Ingredient> | null>>;
  autoFocus?: boolean;
}) {
  const units = useUnits();
  const set = (patch: Partial<Ingredient>) => setEditing((e) => (e ? { ...e, ...patch } : e));

  return (
    <>
      <Field label="Name">
        <input
          type="text"
          autoFocus={autoFocus}
          value={editing.name_pattern ?? editing.name ?? ""}
          onChange={(e) => set({ name_pattern: e.target.value, name: e.target.value })}
          className={FIELD_CLASS}
        />
        {/* Braces mark words a short label can do without. The machine works
            out both forms; nothing else ever sees a brace. */}
        <p className="text-xs text-muted-foreground">
          Put optional words in braces -- <code>Lemon {"{Juice}"}</code> shows as "Lemon Juice"
          where there is room and "Lemon" where there is not.
        </p>
      </Field>
      <Field label="Brand">
        <input
          type="text"
          value={editing.brand || ""}
          onChange={(e) => set({ brand: e.target.value })}
          className={FIELD_CLASS}
        />
      </Field>
      <Field label="Description">
        <textarea
          value={editing.desc || ""}
          onChange={(e) => set({ desc: e.target.value })}
          rows={2}
          className={cn(FIELD_CLASS, "h-auto py-2")}
        />
      </Field>
      {/* What a bottle of it holds and what it cost. Two numbers and a
          division: that is the whole of the cost tracking, and every pour
          writes down the answer at the moment it pours, so buying the next
          bottle at a different price is simply typing the new one here. */}
      <div className="flex gap-4">
        {/* Millilitres whatever the bar reads: 750 is printed on the bottle,
            and 25.4 oz is a figure nobody has ever seen on one. */}
        <Field label="Bottle" unit="ml">
          <VolumeInput
            min={0}
            alwaysMl
            value={editing.bottle_ml ?? 0}
            onCommit={(bottle_ml) => set({ bottle_ml })}
            aria-label="Bottle, in ml"
            className="w-24"
          />
        </Field>
        <Field label="Bottle cost" unit={units.currency}>
          <NumberInput
            min={0}
            value={editing.bottle_cost ?? 0}
            onChange={(bottle_cost) => set({ bottle_cost })}
            className={FIELD_CLASS.replace("w-full", "w-24")}
          />
        </Field>
        {(editing.bottle_ml ?? 0) > 0 && (editing.bottle_cost ?? 0) > 0 && (
          <p className="self-end pb-2 text-xs text-muted-foreground">
            {units.money(((editing.bottle_cost ?? 0) / (editing.bottle_ml ?? 1)) * 44)} per{" "}
            {units.volume(44)}
          </p>
        )}
      </div>

      <div className="flex gap-4">
        <Field label="ABV" unit="%">
          <NumberInput
            min={0}
            max={100}
            value={editing.abv ?? 0}
            onChange={(abv) => set({ abv })}
            className={FIELD_CLASS.replace("w-full", "w-24")}
          />
        </Field>
        {/* Three questions, and they were two for a long time. How strong it
            is, which is a number. What kind of bottle it is, which is the
            shelf's answer -- Campari tastes bitter and is a perfectly good
            shot, while two dashes of Angostura is a seasoning. And what it
            tastes of, which is the palate's.

            Alcohol used to be one of the tastes, which made every bottle
            carrying it choose between two true things: marked Alcohol a sweet
            liqueur was a spirit nothing could sweeten, and marked Sweet it
            was a bottle the machine thought had no alcohol in it. The ABV
            beside these answers that on its own. */}
        <Field label="Kind">
          <select
            value={editing.type ?? 0}
            onChange={(e) => {
              const type = Number(e.target.value);
              const was = editing.type === TYPE_GARNISH;
              const is = type === TYPE_GARNISH;
              // A garnish is never pumped, so the flag follows the kind into
              // and back out of that choice rather than being left set on
              // something that has gone back to being pourable.
              set(was === is ? { type } : { type, external: is });
            }}
            className={FIELD_CLASS.replace("w-full", "")}
          >
            {Object.entries(INGREDIENT_TYPES).map(([val, label]) => (
              <option key={val} value={val}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        {/* Blank is a decision, not a gap: it says the sweetness and tartness
            adjustments are to leave this bottle alone. Hence "None" rather
            than "Unknown" -- everybody knows what Cointreau tastes like. */}
        <Field label="Tastes of">
          <select
            value={editing.character ?? 0}
            onChange={(e) => set({ character: Number(e.target.value) })}
            className={FIELD_CLASS.replace("w-full", "")}
          >
            {Object.entries(INGREDIENT_CHARACTERS).map(([val, label]) => (
              <option key={val} value={val}>
                {label}
              </option>
            ))}
          </select>
        </Field>
      </div>

      {/* Separate from the two above on purpose: a bottle standing on the bar
          rather than plumbed in is still whatever it tastes of, and the
          amounts a recipe asks a person for depend on that. A garnish is the
          one case where the answer is not open -- nothing perches a lime
          wheel on a glass through a length of tubing -- so it is stated
          rather than asked. */}
      {editing.type === TYPE_GARNISH ? (
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <span className="text-sm">Added by hand</span>
            <p className="pt-0.5 text-xs text-muted-foreground">
              A garnish always is. It is left out of every pour and never makes a drink unavailable.
            </p>
          </div>
          <Badge variant="secondary" className="shrink-0">
            Always
          </Badge>
        </div>
      ) : (
        <SwitchRow
          label="Added by hand"
          hint="Never pumped, but still counts towards the drink's balance and strength."
          checked={Boolean(editing.external)}
          onChange={(external) => set({ external })}
        />
      )}
    </>
  );
}

function Field({
  label,
  unit,
  children,
}: {
  label: string;
  /** What the number is counted in. Beside the box rather than in the label,
   *  which is the same rule the settings rows follow: the label names the
   *  thing, the unit describes what you are about to type. */
  unit?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1">
      <label className="text-sm font-medium">{label}</label>
      {unit ? (
        <div className="flex items-center gap-2">
          {children}
          <span className="text-xs text-muted-foreground">{unit}</span>
        </div>
      ) : (
        children
      )}
    </div>
  );
}
