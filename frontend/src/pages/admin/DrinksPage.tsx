import { useState, useEffect, useMemo, useCallback } from "react";
import { toast } from "sonner";
import {
  DndContext,
  type DragEndEvent,
  KeyboardSensor,
  closestCenter,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import { usePressSensor } from "@/hooks/usePressSensor";
import {
  SortableContext,
  arrayMove,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { POUR_ROW, methodRows, movedTo, readMethod } from "@/lib/recipeOrder";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import {
  Plus,
  Trash2,
  Search,
  Droplets,
  GripVertical,
  Hand,
  List,
  PenLine,
  Rows3,
} from "lucide-react";
import type {
  Drink,
  DrinkStyle,
  Ingredient,
  RecipeDraftState,
  DraftIngredientState,
  UnitName,
} from "@/types";
import { UNIT_NAMES, NON_DISPENSABLE_UNITS, INGREDIENT_TYPES } from "@/types";
import {
  fetchDrinks,
  fetchIngredients,
  fetchDispensers,
  fetchStyles,
  saveRecipe,
  deleteRecipe,
  drinkImageFromUrl,
  uploadDrinkImage,
  removeDrinkImage,
} from "@/api";
import { recipeStrength, garnishStep, REFERENCE_ABV, mlToOz, servingSizeOf } from "@/formula";
import UnitBadge from "@/components/UnitBadge";
import {
  childrenOf,
  pathOf,
  reparentOrphans,
  resolvedPour,
  substitutesUnder,
} from "@/lib/ingredientTree";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useUnits } from "@/hooks/useUnits";
import VolumeInput from "@/components/VolumeInput";
import { Button } from "@/components/ui/button";
import RecipeBulkList from "./RecipeBulkList";
import MenuArranger from "./MenuArranger";
import ImagePicker from "@/components/ImagePicker";
import Thumb from "@/components/Thumb";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input, FIELD_CLASS } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Separator } from "@/components/ui/separator";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxList,
} from "@/components/ui/combobox";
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
import Waiting from "@/components/Waiting";
import { EMPTY_LINE, draftFrom, newDraft } from "@/lib/recipeDraft";

export default function DrinksPage() {
  const { options: display } = useDisplayOptions();
  const units = useUnits();
  const [drinks, setDrinks] = useState<Drink[]>([]);
  const [catalogue, setCatalogue] = useState<Ingredient[]>([]);
  const [loadedIds, setLoadedIds] = useState<Set<number>>(new Set());
  const [styles, setStyles] = useState<DrinkStyle[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [draft, setDraft] = useState<RecipeDraftState | null>(null);
  // The recipe as it was when it was opened, or as it was last saved. Held as
  // text because that is the comparison: whether anything in it has changed,
  // not whether it is the same object. Every path that opens one goes through
  // `openDraft`, so there is one place to remember this rather than six.
  const [asOpened, setAsOpened] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [mode, setMode] = useState<"edit" | "list" | "arrange">("edit");

  /** Put a recipe in the editor, and remember it as the unchanged one. */
  const openDraft = (value: RecipeDraftState | null) => {
    setDraft(value);
    setAsOpened(value === null ? null : JSON.stringify(value));
  };

  const load = () =>
    Promise.all([
      fetchDrinks({ all: true }),
      fetchIngredients(),
      // Knowing what is plumbed is a nicety -- it only powers the hints below
      // each line. Losing it should not take the recipe list down with it.
      fetchDispensers().catch(() => []),
      fetchStyles().catch(() => []),
    ])
      .then(([d, i, dispensers, s]) => {
        setLoadError(null);
        setDrinks(d);
        setCatalogue(reparentOrphans(i));
        setLoadedIds(
          new Set(
            dispensers
              .filter((x) => x.connected && x.level_state !== 0)
              .map((x) => x.ingredient_id)
              .filter(Boolean)
          )
        );
        setStyles(s);
      })
      .catch((err: Error) => setLoadError(err.message))
      .finally(() => setLoading(false));

  useEffect(() => {
    load();
  }, []);

  // Never while a recipe is open. A drink somebody is halfway through
  // building is the clearest case of state that is not the machine's to
  // replace -- see the `when` argument on the hook.
  useLiveRefresh(load, !draft);

  const abvById = useMemo(() => new Map(catalogue.map((i) => [i.id, i.abv])), [catalogue]);
  const nameById = useMemo(() => new Map(catalogue.map((i) => [i.id, i.name])), [catalogue]);
  const ingredientNames = useMemo(() => catalogue.map((i) => i.name), [catalogue]);
  // What kind of bottle each is, which is what says whether a line is a
  // garnish. Lowercased to match the names the menu uses on the wire.
  const typeById = useMemo(
    () =>
      new Map(catalogue.map((i) => [i.id, (INGREDIENT_TYPES[i.type] ?? "Unknown").toLowerCase()])),
    [catalogue]
  );

  // A recipe should name the most generic thing that will work, and then the
  // machine pours whatever is loaded beneath it. Both halves of that need
  // saying here: what this line would accept, and what it would pour tonight.
  const lineHint = useCallback(
    (ingredientId: number, choice: DraftIngredientState["choice"]) => {
      const item = catalogue.find((i) => i.id === ingredientId);
      if (!item) return null;

      const accepts = substitutesUnder(catalogue, ingredientId);
      const preferred = accepts.find((i) => i.id === choice?.preferred && loadedIds.has(i.id));
      const approved = [
        ...(choice?.alternatives ?? []),
        ...(choice?.guest_alternatives ?? []),
      ].find((k) => loadedIds.has(k));
      const pours =
        choice?.mode === "exact"
          ? loadedIds.has(item.id)
            ? item
            : null
          : (preferred ??
            resolvedPour(catalogue, ingredientId, loadedIds) ??
            ((!item.components?.length && catalogue.find((i) => i.id === approved)) || null));
      const parent = item.parent_id ? catalogue.find((i) => i.id === item.parent_id) : null;

      return {
        accepts: choice?.mode === "exact" ? [] : accepts.map((i) => i.name),
        pours,
        // Made rather than poured. The shares live on the ingredient, so the
        // editor can say what this line will really put in the glass.
        madeFrom:
          choice?.mode !== "exact" && !pours && item.components?.length
            ? item.components
                .map((c) => catalogue.find((i) => i.id === c.component_id)?.name)
                .filter((name): name is string => Boolean(name))
            : null,
        // Pinning a recipe to one bottle quietly narrows the menu, so the
        // broader option is offered rather than assumed.
        broaden: parent && item.can_substitute !== false ? parent : null,
      };
    },
    [catalogue, loadedIds]
  );

  // The closing line the garnishes imply, shown so the author can see what a
  // drinker will, without it becoming a step that can fall out of step.
  const draftGarnish = useMemo(() => {
    if (!draft) return null;
    return garnishStep(
      draft.ingredients.map((line) => ({
        name: nameById.get(line.ingredient_id) ?? "",
        value: line.value,
        type: typeById.get(line.ingredient_id) ?? "unknown",
      })),
      draft.steps
    );
  }, [draft, nameById, typeById]);

  // Whether this recipe states its own size, or needs one given.
  const serving = useMemo(() => servingSizeOf(draft?.ingredients ?? []), [draft?.ingredients]);

  /**
   * A new ingredient row, matching how this recipe is already written.
   *
   * A recipe in real measures gets the standard pour, which is what you would
   * reach for writing one down; a parts recipe gets one part. Mixing the two
   * on the same recipe is what makes a size ambiguous, so the existing lines
   * decide rather than a fixed default.
   */
  const newLine = (): DraftIngredientState => {
    const existing = draft?.ingredients ?? [];
    const absolute = existing.length > 0 && existing.every((i) => i.unit !== "parts");
    if (!absolute) return { ...EMPTY_LINE };
    // Whatever unit the recipe is already in, expressed in that unit.
    const unit: UnitName = existing.some((i) => i.unit === "oz") ? "oz" : "ml";
    const ml = display.standard_pour_ml;
    return {
      ...EMPTY_LINE,
      unit,
      value: unit === "oz" ? Number(mlToOz(ml).toFixed(2)) : ml,
    };
  };

  const strength = useMemo(
    () =>
      draft
        ? recipeStrength(
            draft.ingredients.map((line) => ({
              ...line,
              ingredient_id: line.manual
                ? line.ingredient_id
                : (lineHint(line.ingredient_id, line.choice)?.pours?.id ?? line.ingredient_id),
            })),
            // Strength has to be worked out against the size that will actually
            // be poured, which for a recipe in real amounts is its own total.
            serving.derived ? serving.ml : draft.sugg_size,
            abvById
          )
        : null,
    [draft, serving, abvById, lineHint]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return drinks;
    return drinks.filter((d) => `${d.name} ${d.style}`.toLowerCase().includes(q));
  }, [drinks, query]);

  const patch = (changes: Partial<RecipeDraftState>) =>
    setDraft((d) => (d ? { ...d, ...changes } : d));

  const patchLine = (index: number, changes: Partial<DraftIngredientState>) =>
    setDraft((d) =>
      d
        ? {
            ...d,
            ingredients: d.ingredients.map((line, i) =>
              i === index ? { ...line, ...changes } : line
            ),
          }
        : d
    );

  const sensors = useSensors(
    usePressSensor(),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  );

  /**
   * The order ingredients are written in, which is the order they are read in.
   *
   * Nothing else depends on it -- the pumps are told what to pour, not in what
   * order -- so this is purely how the recipe reads, on the card and on the
   * drink page.
   */
  const dropIngredient = ({ active, over }: DragEndEvent) =>
    setDraft((d) => {
      if (!d || !over || active.id === over.id) return d;
      const ids = d.ingredients.map((_, i) => `ingredient:${i}`);
      const from = ids.indexOf(String(active.id));
      const to = ids.indexOf(String(over.id));
      if (from < 0 || to < 0) return d;
      return { ...d, ingredients: arrayMove(d.ingredients, from, to) };
    });

  /**
   * The method, and the machine's turn in it, which are one list to drag.
   *
   * Dragging a step below the pour and dragging the pour above a step are the
   * same gesture, and both come back from `readMethod` as one answer. The
   * lines that name a step by its position follow it -- see `movedTo`, and
   * `removeStep` below, which has the same job when one goes.
   */
  const dropMethod = ({ active, over }: DragEndEvent) =>
    setDraft((d) => {
      if (!d || !over || active.id === over.id) return d;
      const rows = methodRows(d.steps.length, d.steps_before_pour);
      const from = rows.indexOf(String(active.id));
      const to = rows.indexOf(String(over.id));
      if (from < 0 || to < 0) return d;

      const { order, stepsBeforePour } = readMethod(arrayMove(rows, from, to));
      const where = movedTo(order);
      return {
        ...d,
        steps: order.map((was) => d.steps[was]),
        steps_before_pour: stepsBeforePour,
        ingredients: d.ingredients.map((line) => ({ ...line, step: where(line.step) })),
      };
    });

  const removeStep = (index: number) =>
    setDraft((d) =>
      d
        ? {
            ...d,
            steps: d.steps.filter((_, i) => i !== index),
            // The pour marker counts the steps above it, so deleting one of
            // those has to bring it up with them. Left alone, the boundary
            // would stay on its number and quietly swallow the step that had
            // been the first one after the pour.
            steps_before_pour:
              index < d.steps_before_pour ? d.steps_before_pour - 1 : d.steps_before_pour,
            ingredients: d.ingredients.map((line) => ({
              ...line,
              step:
                line.step === index
                  ? null
                  : line.step !== null && line.step > index
                    ? line.step - 1
                    : line.step,
            })),
          }
        : d
    );

  /**
   * Whether anything has been changed since it was opened or last saved.
   *
   * A whole-draft comparison rather than a flag set by each edit: the editor
   * has a dozen ways to change a recipe and would need every one of them to
   * remember, where this needs none of them to. It also gets undoing right --
   * type into a field and type it back, and there is nothing to save, which a
   * flag would have insisted there was.
   */
  const dirty = draft !== null && JSON.stringify(draft) !== asOpened;

  const handleSave = async () => {
    if (!draft) return;
    if (!draft.name.trim()) {
      toast.error("A recipe needs a name");
      return;
    }
    if (draft.ingredients.some((l) => !l.ingredient_id)) {
      toast.error("Every ingredient line needs an ingredient");
      return;
    }

    setSaving(true);
    try {
      const saved = await saveRecipe(draft);
      toast.success(`${saved.name} saved`);
      await load();
      openDraft(draftFrom(saved));
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!draft?.id) return;
    try {
      await deleteRecipe(draft.id);
      toast.success("Recipe deleted");
      openDraft(null);
      await load();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setConfirmDelete(false);
    }
  };

  if (loading) {
    return <Waiting />;
  }

  const retry = (
    <div role="alert" className="mx-auto flex max-w-6xl items-center justify-between gap-4 p-4">
      <span>Couldn’t load recipes. {loadError}</span>
      <Button onClick={() => void load()}>Try again</Button>
    </div>
  );
  if (loadError && !drinks.length && !draft) return retry;

  const modeSwitch = (
    <>
      {loadError && retry}
      <div className="mx-auto mb-4 flex max-w-6xl items-center justify-between gap-3 px-4 pt-6">
        <h1 className="text-xl font-semibold">Recipes</h1>
        <div className="bg-card flex gap-1 rounded-lg border p-1">
          <Button
            size="sm"
            variant={mode === "edit" ? "secondary" : "ghost"}
            onClick={() => setMode("edit")}
          >
            <PenLine className="mr-1.5 h-3.5 w-3.5" />
            Edit one
          </Button>
          <Button
            size="sm"
            variant={mode === "list" ? "secondary" : "ghost"}
            onClick={() => setMode("list")}
          >
            <List className="mr-1.5 h-3.5 w-3.5" />
            Bulk edit
          </Button>
          {/* "Arrange" said what the screen does to somebody who already knew
            it was there. Sections are made, named and ordered here and
            nowhere else, so the label is the thing rather than the verb. */}
          <Button
            size="sm"
            variant={mode === "arrange" ? "secondary" : "ghost"}
            onClick={() => setMode("arrange")}
          >
            <Rows3 className="mr-1.5 h-3.5 w-3.5" />
            Sections
          </Button>
        </div>
      </div>
    </>
  );

  if (mode === "arrange") {
    return (
      <>
        {modeSwitch}
        <div className="mx-auto max-w-3xl px-4 pb-10">
          <MenuArranger drinks={drinks} onChanged={load} />
        </div>
      </>
    );
  }

  if (mode === "list") {
    return (
      <>
        {modeSwitch}
        <div className="mx-auto max-w-6xl px-4 pb-10">
          <RecipeBulkList
            drinks={drinks}
            onChanged={load}
            onEdit={(d) => {
              openDraft(draftFrom(d));
              setMode("edit");
            }}
          />
        </div>
      </>
    );
  }

  return (
    <>
      {modeSwitch}
      <div className="mx-auto grid max-w-6xl gap-6 px-4 pb-10 lg:grid-cols-[280px_1fr]">
        <aside className="space-y-3">
          <div className="flex items-center gap-2">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Find a recipe"
                aria-label="Find a recipe"
                className="pl-9"
              />
            </div>
            <Button size="icon" aria-label="New recipe" onClick={() => openDraft(newDraft())}>
              <Plus className="h-4 w-4" />
            </Button>
          </div>

          <div className="max-h-[70vh] space-y-1 overflow-y-auto pr-1">
            {filtered.map((d) => (
              <button
                key={d.id}
                onClick={() => openDraft(draftFrom(d))}
                className={`flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-sm transition-colors hover:bg-accent ${
                  draft?.id === d.id ? "bg-accent font-medium" : ""
                }`}
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  <Thumb item={d} size={32} />
                  <span className="truncate">{d.name}</span>
                  <UnitBadge ingredients={d.ingredients} />
                </span>
                {!d.available && (
                  <Badge variant="outline" className="ml-2 shrink-0">
                    out
                  </Badge>
                )}
              </button>
            ))}
            {filtered.length === 0 && (
              <p className="px-3 py-6 text-center text-sm text-muted-foreground">
                No recipes match that.
              </p>
            )}
          </div>
        </aside>

        {!draft ? (
          <div className="bg-card flex min-h-[40vh] flex-col items-center justify-center gap-3 rounded-lg border border-dashed text-center">
            <p className="text-muted-foreground">Pick a recipe to edit, or start a new one.</p>
            <Button onClick={() => openDraft(newDraft())}>
              <Plus className="mr-2 h-4 w-4" />
              New recipe
            </Button>
          </div>
        ) : (
          <div className="space-y-6">
            <div className="sticky top-0 z-10 -mx-1 flex items-center justify-between gap-3 bg-background/95 px-1 py-2 backdrop-blur">
              <h2 className="truncate text-xl font-semibold">{draft.name || "New recipe"}</h2>
              <div className="flex shrink-0 gap-2">
                {draft.id > 0 && (
                  <Button variant="ghost" onClick={() => setConfirmDelete(true)}>
                    Delete
                  </Button>
                )}
                <Button variant="outline" onClick={() => openDraft(null)}>
                  Cancel
                </Button>
                {/* Nothing to save is not a thing to offer. A recipe just
                    opened, or just saved, has a Save button that would write
                    back exactly what is already there. */}
                <Button onClick={handleSave} disabled={saving || !dirty}>
                  {saving ? "Saving…" : !dirty && draft.id > 0 ? "Saved" : "Save"}
                </Button>
              </div>
            </div>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Details</CardTitle>
                {/* Up here because it is the one thing on this card somebody
                    opens the recipe to do and nothing else: taking a drink off
                    the menu for the night is not editing the recipe, and it
                    was under the pictures, a scroll away, behind everything
                    that is. */}
                <CardAction>
                  <Label
                    htmlFor="r-available"
                    className="flex items-center gap-2 text-sm font-normal"
                  >
                    On the menu
                    <Switch
                      id="r-available"
                      checked={draft.available}
                      onCheckedChange={(v) => patch({ available: v })}
                    />
                  </Label>
                </CardAction>
              </CardHeader>
              <CardContent className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="r-name">Name</Label>
                  <Input
                    id="r-name"
                    value={draft.name}
                    onChange={(e) => patch({ name: e.target.value })}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="r-style">Section</Label>
                  {/* A list rather than a text field: two spellings of the same
                      section used to make two headings on the menu. New ones
                      are made where the menu is arranged. */}
                  <select
                    id="r-style"
                    value={draft.style_id ?? 0}
                    onChange={(e) => patch({ style_id: Number(e.target.value) })}
                    className={FIELD_CLASS}
                  >
                    {/* Named as the menu names it: a drink in no section is
                        shown under that heading, so calling it something else
                        here is two words for one place. */}
                    <option value={0}>{display.unfiled_label}</option>
                    {styles.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-2 sm:col-span-2">
                  <Label htmlFor="r-desc">Description</Label>
                  <Textarea
                    id="r-desc"
                    rows={2}
                    value={draft.desc}
                    onChange={(e) => patch({ desc: e.target.value })}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="r-size">Serving size</Label>
                  {serving.derived ? (
                    // The amounts already add up to a size; an editable field
                    // here would only let the two disagree.
                    <>
                      <div className="flex items-center gap-2">
                        <Input
                          id="r-size"
                          type="text"
                          value={units.volume(serving.ml)}
                          disabled
                          readOnly
                        />
                        <span className="text-xs text-muted-foreground">{units.unit}</span>
                      </div>
                      <p className="text-xs text-muted-foreground">
                        Added up from the amounts below.
                      </p>
                    </>
                  ) : (
                    <>
                      <div className="flex items-center gap-2">
                        <VolumeInput
                          id="r-size"
                          min={0}
                          value={draft.sugg_size}
                          aria-label={`Serving size, in ${units.unit}`}
                          onCommit={(ml) => patch({ sugg_size: ml })}
                        />
                        <span className="text-xs text-muted-foreground">{units.unit}</span>
                      </div>
                      <p className="text-xs text-muted-foreground">
                        Parts are a ratio, so this recipe needs a size of its own.
                      </p>
                    </>
                  )}
                </div>
                <div className="space-y-2 sm:col-span-2">
                  <Label>Pictures</Label>
                  {draft.id ? (
                    <ImagePicker
                      light={draft.image_light}
                      dark={draft.image_dark}
                      onUpload={(file, mode, original) =>
                        uploadDrinkImage(draft.id, file, mode, original)
                      }
                      onFromUrl={(url, mode) => drinkImageFromUrl(draft.id, url, mode)}
                      onRemove={(mode) => removeDrinkImage(draft.id, mode)}
                      onChange={(mode, url) =>
                        patch(mode === "dark" ? { image_dark: url } : { image_light: url })
                      }
                    />
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      Save the recipe first, then add pictures.
                    </p>
                  )}
                </div>
              </CardContent>
            </Card>

            {/* What is in it and how it is made, in one card.
                
                They were two, and the seam between them was doing real work:
                an ingredient had to say which step it belonged to through a
                dropdown, because there was no way to put it next to one. The
                list is the answer -- everything above the pour marker happens
                before the pumps run, everything below happens after, and an
                ingredient is simply poured when the marker says so. */}
            <Card>
              <CardHeader className="space-y-0">
                <CardTitle className="text-base">Recipe</CardTitle>
              </CardHeader>
              <CardContent className="space-y-6">
                <section className="space-y-3">
                  <h3 className="text-sm font-medium text-muted-foreground">Ingredients</h3>
                  <DndContext
                    sensors={sensors}
                    collisionDetection={closestCenter}
                    onDragEnd={dropIngredient}
                  >
                    <SortableContext
                      items={draft.ingredients.map((_, i) => `ingredient:${i}`)}
                      strategy={verticalListSortingStrategy}
                    >
                      <div className="space-y-2">
                        {draft.ingredients.map((line, index) => {
                          // Never going through a pump whatever the line says: the
                          // mixer skips these outright.
                          const external = Boolean(
                            catalogue.find((i) => i.id === line.ingredient_id)?.external
                          );
                          // The unit is what decides this, and `external` no
                          // longer comes into it: that says the drink can be made
                          // without the bottle, not that a pump may never hold one.
                          const pumpable = !NON_DISPENSABLE_UNITS.includes(line.unit);
                          const hint = lineHint(line.ingredient_id, line.choice);
                          const products = substitutesUnder(catalogue, line.ingredient_id).filter(
                            (i) => !i.external
                          );
                          const mode = line.choice?.mode ?? "any";
                          // What the machine will really do with this line, in the
                          // order somebody scanning the list needs to know it: a
                          // line nothing can pour is a fault, what it is built from
                          // is a surprise, and what it pours is the everyday answer.
                          //
                          // Except where nothing was ever going to pour it. An
                          // external ingredient with no bottle behind it is the
                          // recipe working as written, so it is stated rather than
                          // complained about.
                          const blocked = Boolean(
                            pumpable && !external && hint && !hint.madeFrom && !hint.pours
                          );
                          const status = !hint
                            ? ""
                            : pumpable && hint.madeFrom?.length
                              ? `Made from ${hint.madeFrom.join(", ")}`
                              : pumpable && !hint.madeFrom
                                ? hint.pours
                                  ? `Pours ${hint.pours.name}${
                                      hint.pours.id !== line.ingredient_id ? " right now" : ""
                                    }`
                                  : external
                                    ? "Added by hand, unless a pump is given one"
                                    : "Nothing loaded can make this"
                                : "";
                          // The rest of what the old three-line hint said. Kept, but
                          // where it costs no height: a row somebody is reading past
                          // should not spend four lines telling them it is fine.
                          const detail = [
                            hint?.accepts.length ? `Any of: ${hint.accepts.join(", ")}` : "",
                            status,
                            hint?.broaden
                              ? `Sits under ${hint.broaden.name} \u2014 choose that instead to accept any of them.`
                              : "",
                          ]
                            .filter(Boolean)
                            .join("\n");
                          return (
                            <SortableRow
                              key={index}
                              id={`ingredient:${index}`}
                              label={`Move ingredient ${index + 1}`}
                              className="bg-card flex items-center gap-2 rounded-md border px-2 py-1.5"
                            >
                              <div className="min-w-0 flex-1 sm:max-w-[15rem]">
                                <Combobox
                                  items={ingredientNames}
                                  value={nameById.get(line.ingredient_id) ?? ""}
                                  onValueChange={(name: string | null) => {
                                    const match = catalogue.find((i) => i.name === name);
                                    const wasExternal = external;
                                    const isExternal = Boolean(match?.external);
                                    patchLine(index, {
                                      ingredient_id: match?.id ?? 0,
                                      choice: null,
                                      // Only touched when the answer changes, so a line
                                      // deliberately marked by hand stays that way.
                                      ...(isExternal
                                        ? { manual: true }
                                        : wasExternal
                                          ? { manual: false }
                                          : {}),
                                    });
                                  }}
                                >
                                  <ComboboxInput
                                    placeholder="Choose an ingredient"
                                    aria-label={`Ingredient ${index + 1}`}
                                  />
                                  <ComboboxContent>
                                    <ComboboxEmpty>No ingredient found.</ComboboxEmpty>
                                    <ComboboxList>
                                      {(name: string) => {
                                        const item = catalogue.find((i) => i.name === name);
                                        const where = item ? pathOf(catalogue, item.id) : [];
                                        return (
                                          <ComboboxItem key={name} value={name}>
                                            <span className="flex w-full items-baseline justify-between gap-3">
                                              <span
                                                className={
                                                  item && childrenOf(catalogue, item.id).length > 0
                                                    ? "font-medium"
                                                    : undefined
                                                }
                                              >
                                                {name}
                                              </span>
                                              {where.length > 0 && (
                                                <span className="truncate text-xs text-muted-foreground">
                                                  {where.map((n) => n.name).join(" / ")}
                                                </span>
                                              )}
                                            </span>
                                          </ComboboxItem>
                                        );
                                      }}
                                    </ComboboxList>
                                  </ComboboxContent>
                                </Combobox>
                                {line.ingredient_id > 0 && pumpable && !line.manual && (
                                  <details className="mt-1 text-xs">
                                    <summary className="cursor-pointer">
                                      {mode === "exact"
                                        ? "Exact only"
                                        : mode === "prefer"
                                          ? "Prefer " +
                                            (nameById.get(line.choice?.preferred ?? 0) ??
                                              "unavailable product")
                                          : "Any matching product"}
                                      {line.choice?.guest_alternatives?.length
                                        ? " · ask guest"
                                        : line.choice?.alternatives?.length
                                          ? " · alternatives approved"
                                          : ""}
                                    </summary>
                                    <div className="grid gap-2 py-2">
                                      <select
                                        className="w-full rounded border bg-background p-2"
                                        aria-label="Substitution policy"
                                        value={mode}
                                        onChange={(e) => {
                                          const next = e.target.value as "any" | "exact" | "prefer";
                                          patchLine(index, {
                                            choice: {
                                              mode: next,
                                              guest_alternatives:
                                                next === "exact"
                                                  ? []
                                                  : (line.choice?.guest_alternatives ?? []),
                                              preferred: next === "prefer" ? products[0]?.id : 0,
                                              alternatives:
                                                next === "exact"
                                                  ? []
                                                  : (line.choice?.alternatives ?? []),
                                            },
                                          });
                                        }}
                                      >
                                        <option value="any">Any matching product</option>
                                        <option disabled={!products.length} value="prefer">
                                          Preferred product
                                        </option>
                                        <option value="exact">Exact only</option>
                                      </select>
                                      {mode === "prefer" && (
                                        <select
                                          className="w-full rounded border bg-background p-2"
                                          aria-label="Preferred product"
                                          value={line.choice?.preferred}
                                          onChange={(e) =>
                                            patchLine(index, {
                                              choice: {
                                                ...line.choice,
                                                mode: "prefer",
                                                preferred: +e.target.value,
                                              },
                                            })
                                          }
                                        >
                                          {products.map((i) => (
                                            <option key={i.id} value={i.id}>
                                              {i.name}
                                            </option>
                                          ))}
                                        </select>
                                      )}
                                      {mode !== "exact" && (
                                        <details>
                                          <summary className="cursor-pointer">
                                            Approve other bottles for this recipe
                                          </summary>
                                          <div className="grid max-h-44 gap-2 overflow-auto py-2">
                                            {catalogue
                                              .filter(
                                                (i) =>
                                                  !i.external &&
                                                  i.type !== 4 &&
                                                  i.id !== line.ingredient_id &&
                                                  !products.some((p) => p.id === i.id)
                                              )
                                              .map((i) => {
                                                const ids = line.choice?.alternatives ?? [];
                                                const guest = line.choice?.guest_alternatives ?? [];
                                                return (
                                                  <label className="grid gap-1" key={i.id}>
                                                    {i.name} · {i.abv}%
                                                    <select
                                                      className="w-full rounded border bg-background p-2"
                                                      value={
                                                        guest.includes(i.id)
                                                          ? "guest"
                                                          : ids.includes(i.id)
                                                            ? "auto"
                                                            : "off"
                                                      }
                                                      onChange={(e) => {
                                                        const value = e.target.value;
                                                        patchLine(index, {
                                                          choice: {
                                                            ...line.choice,
                                                            mode,
                                                            alternatives: [
                                                              ...ids.filter((k) => k !== i.id),
                                                              ...(value === "auto" ? [i.id] : []),
                                                            ],
                                                            guest_alternatives: [
                                                              ...guest.filter((k) => k !== i.id),
                                                              ...(value === "guest" ? [i.id] : []),
                                                            ],
                                                          },
                                                        });
                                                      }}
                                                    >
                                                      <option value="off">Do not offer</option>
                                                      <option value="guest">
                                                        Ask guest each time
                                                      </option>
                                                      <option value="auto">
                                                        Allow automatically
                                                      </option>
                                                    </select>
                                                  </label>
                                                );
                                              })}
                                          </div>
                                        </details>
                                      )}
                                      <p>{status}</p>
                                    </div>
                                  </details>
                                )}
                              </div>

                              {/* Truncated, with the whole of it on the title: the
                            row stays one line and nothing that was said before
                            has stopped being available. */}
                              <p
                                className={`hidden min-w-0 flex-1 truncate text-xs lg:block ${
                                  blocked ? "text-destructive" : "text-muted-foreground"
                                }`}
                                title={detail || undefined}
                              >
                                {status}
                              </p>

                              <Input
                                className="w-20 shrink-0"
                                type="number"
                                min={0}
                                step={0.25}
                                value={line.value}
                                aria-label={`Amount for ingredient ${index + 1}`}
                                onChange={(e) =>
                                  patchLine(index, { value: Number(e.target.value) })
                                }
                              />

                              <Select
                                value={line.unit}
                                onValueChange={(v: string | null) =>
                                  patchLine(index, { unit: (v as UnitName) ?? "parts" })
                                }
                              >
                                <SelectTrigger
                                  className="w-24 shrink-0"
                                  aria-label={`Unit for ingredient ${index + 1}`}
                                >
                                  <SelectValue />
                                </SelectTrigger>
                                <SelectContent>
                                  {UNIT_NAMES.map((u) => (
                                    <SelectItem key={u} value={u}>
                                      {u}
                                    </SelectItem>
                                  ))}
                                </SelectContent>
                              </Select>

                              {/* One control, three meanings, and a tooltip for
                            which: the machine pours this, you pour it because
                            the recipe says so, or nobody had a choice. */}
                              {pumpable ? (
                                <Button
                                  variant="ghost"
                                  size="icon"
                                  aria-pressed={line.manual}
                                  aria-label={`Add ingredient ${index + 1} by hand`}
                                  title={line.manual ? "Added by hand" : "Poured by the machine"}
                                  className={`shrink-0 ${
                                    line.manual ? "text-primary" : "text-muted-foreground"
                                  }`}
                                  onClick={() => patchLine(index, { manual: !line.manual })}
                                >
                                  <Hand className="h-4 w-4" />
                                </Button>
                              ) : (
                                <span
                                  className="flex size-9 shrink-0 items-center justify-center text-muted-foreground"
                                  title={
                                    external
                                      ? "On the bar, not plumbed in \u2014 always added by hand"
                                      : line.unit === "pcs"
                                        ? "A garnish \u2014 always added by hand"
                                        : "Below the pump's range \u2014 always added by hand"
                                  }
                                >
                                  <Hand className="h-4 w-4" aria-hidden />
                                  <span className="sr-only">Always added by hand</span>
                                </span>
                              )}

                              <Button
                                variant="ghost"
                                size="icon"
                                className="shrink-0 text-muted-foreground"
                                aria-label={`Remove ingredient ${index + 1}`}
                                onClick={() =>
                                  patch({
                                    ingredients: draft.ingredients.filter((_, i) => i !== index),
                                  })
                                }
                              >
                                <Trash2 className="h-4 w-4" />
                              </Button>
                            </SortableRow>
                          );
                        })}
                      </div>
                    </SortableContext>
                  </DndContext>

                  {/* At the end of the list, where the next one goes. A button
                    in the header adds rows out of sight once a recipe is more
                    than a few lines long. */}
                  <button
                    type="button"
                    onClick={() => patch({ ingredients: [...draft.ingredients, newLine()] })}
                    className="bg-card flex w-full items-center justify-center gap-1.5 rounded-md border border-dashed py-3 text-sm text-muted-foreground transition-colors hover:bg-accent/60 hover:text-foreground"
                  >
                    <Plus className="h-4 w-4" />
                    Add an ingredient
                  </button>
                </section>

                <section className="space-y-2">
                  <h3 className="text-sm font-medium text-muted-foreground">Method</h3>
                  <DndContext
                    sensors={sensors}
                    collisionDetection={closestCenter}
                    onDragEnd={dropMethod}
                  >
                    <SortableContext
                      items={methodRows(draft.steps.length, draft.steps_before_pour)}
                      strategy={verticalListSortingStrategy}
                    >
                      <div className="space-y-2">
                        {methodRows(draft.steps.length, draft.steps_before_pour).map((row) => {
                          if (row === POUR_ROW) {
                            return (
                              <SortableRow
                                key={row}
                                id={row}
                                label="Move where Bartendro pours"
                                className="flex items-center gap-2 rounded-md border border-primary/40 bg-primary/5 px-2 py-1.5"
                              >
                                <PourMarker />
                              </SortableRow>
                            );
                          }

                          const index = Number(row.slice("step:".length));
                          return (
                            <SortableRow
                              key={row}
                              id={row}
                              label={`Move step ${index + 1}`}
                              className="bg-card flex items-start gap-2 rounded-md border px-2 py-1.5"
                            >
                              <span className="mt-1.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-medium">
                                {index + 1}
                              </span>
                              <Textarea
                                rows={2}
                                value={draft.steps[index].text}
                                aria-label={`Step ${index + 1}`}
                                placeholder="Stir well until the cocktail is chilled."
                                onChange={(e) =>
                                  patch({
                                    steps: draft.steps.map((s, i) =>
                                      i === index ? { text: e.target.value } : s
                                    ),
                                  })
                                }
                              />
                              <Button
                                variant="ghost"
                                size="icon"
                                className="shrink-0 text-muted-foreground"
                                aria-label={`Remove step ${index + 1}`}
                                onClick={() => removeStep(index)}
                              >
                                <Trash2 className="h-4 w-4" />
                              </Button>
                            </SortableRow>
                          );
                        })}
                      </div>
                    </SortableContext>
                  </DndContext>

                  {/* The same row as the ingredients have, in the same place.
                      One was a dashed row at the foot of its list and the
                      other a button in a heading, which made adding a step and
                      adding an ingredient look like different kinds of act. */}
                  <button
                    type="button"
                    onClick={() => patch({ steps: [...draft.steps, { text: "" }] })}
                    className="bg-card flex w-full items-center justify-center gap-1.5 rounded-md border border-dashed py-3 text-sm text-muted-foreground transition-colors hover:bg-accent/60 hover:text-foreground"
                  >
                    <Plus className="h-4 w-4" />
                    Add a step
                  </button>

                  {/* Shown, not stored. The recipe's garnishes already say this,
                    and a step written out here would go stale the moment one of
                    them changed. Write a garnish step by hand and this makes
                    way for it. */}
                  {draftGarnish && (
                    <p className="bg-card rounded-md border border-dashed px-3 py-2 text-sm text-muted-foreground">
                      <span className="font-medium">{draftGarnish}</span>
                      <span className="block pt-0.5 text-xs">
                        Added automatically from the garnishes above.
                      </span>
                    </p>
                  )}
                </section>
              </CardContent>
            </Card>

            {strength && draft.ingredients.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">As written</CardTitle>
                </CardHeader>
                <CardContent>
                  <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                    <Stat
                      label="Volume"
                      value={units.volume(strength.totalMl)}
                      sub={units.metric ? "total" : `${strength.totalMl.toFixed(0)} ml`}
                    />
                    <Stat
                      label="Alcohol"
                      value={units.volume(strength.ethanolMl)}
                      sub="pure ethanol"
                    />
                    <Stat
                      label="Standard drinks"
                      value={strength.standardDrinks.toFixed(2)}
                      sub="US, 17.7 ml each"
                    />
                    <Stat
                      label="Equivalent"
                      value={units.volume(strength.ethanolMl / REFERENCE_ABV)}
                      sub="of 80 proof"
                    />
                  </dl>
                  <Separator className="my-4" />
                  <p className="text-sm text-muted-foreground">
                    Effective strength {(strength.effectiveAbv * 100).toFixed(1)}% ABV. Dashes count
                    towards it and are never pumped; garnishes have no volume and count towards
                    nothing.
                  </p>
                </CardContent>
              </Card>
            )}
          </div>
        )}

        <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Delete {draft?.name}?</AlertDialogTitle>
              <AlertDialogDescription>
                This removes the recipe, its ingredients and its method. Pour history is kept.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Keep it</AlertDialogCancel>
              <AlertDialogAction onClick={handleDelete}>Delete</AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>
    </>
  );
}

function Stat({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div>
      <dt className="text-xs tracking-wide text-muted-foreground uppercase">{label}</dt>
      <dd className="mt-1 text-lg font-semibold tabular-nums">{value}</dd>
      <dd className="text-xs text-muted-foreground">{sub}</dd>
    </div>
  );
}

/**
 * A row with a handle on it, around whatever the row happens to be.
 *
 * The ingredient row and the step row have nothing in common to look at, so
 * this wraps rather than replaces them: the handle, the lift and the drop are
 * here, and what is being dragged stays where it was written. A component per
 * kind of row would have meant hoisting half the editor's closures out with
 * it.
 *
 * The handle is a button, and the keyboard sensor is wired below, so this is
 * still reorderable without a pointer -- which is what the arrows used to be
 * for and the reason they could not simply be deleted.
 */
function SortableRow({
  id,
  label,
  className = "",
  children,
}: {
  id: string;
  label: string;
  className?: string;
  children: React.ReactNode;
}) {
  const {
    attributes,
    listeners,
    setNodeRef,
    setActivatorNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id });

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={`${className} ${isDragging ? "opacity-40" : ""}`}
    >
      <button
        type="button"
        ref={setActivatorNodeRef}
        {...attributes}
        {...listeners}
        aria-label={label}
        className="shrink-0 cursor-grab touch-none rounded p-1 text-muted-foreground hover:text-foreground active:cursor-grabbing"
      >
        <GripVertical className="h-4 w-4" />
      </button>
      {children}
    </div>
  );
}

/**
 * Where the machine takes its turn, shown among the steps it sits between.
 *
 * A recipe is one procedure and the pour is one step in it, so this is a row
 * in the same list rather than a heading over two lists. Everything above it
 * is asked of the guest before the pumps run -- a shaker under the spout, ice
 * in it -- and everything below it is asked once the drink is poured.
 *
 * It moves with the same arrows the steps do. Nothing else has to follow,
 * because it sits between steps rather than on one: moving a step across it
 * changes which side that step is on, and the count stays where it was.
 */
function PourMarker() {
  return (
    <span className="flex flex-1 items-center gap-2 text-sm font-medium">
      <Droplets className="h-4 w-4 shrink-0 text-primary" aria-hidden />
      Bartendro pours
    </span>
  );
}
