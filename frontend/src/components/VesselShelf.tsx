import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Milk, Trash2 } from "lucide-react";
import { createGlassType, deleteGlassType, fetchGlassTypes, retireContainer } from "@/api";
import type { Container, GlassType } from "@/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import VolumeInput from "@/components/VolumeInput";
import { useUnits } from "@/hooks/useUnits";
import { percentFull } from "@/lib/vessels";

/**
 * The vessels standing on the pumps, by shape.
 *
 * Here rather than on a tab of its own because this is the page somebody is
 * standing at with a jug in their hand. There was a Bottles tab; it held a
 * list, a form for entering a spare in a cupboard, and a second copy of the
 * shapes idea. The cupboard is not a thing this bar has, the list belongs
 * beside the pumps, and there is one shapes table now — the same one the
 * glasses use, because a mason jar is a glass when somebody drinks out of it.
 *
 * Shapes exist to save typing: "1 L Mason, 1000 ml, low at 150" once, and then
 * tap six tags. The thresholds are the better half of that. What a tube leaves
 * behind depends on the shape of the bottom, which is the same for every jar
 * of that shape, so it is a fact worth saying once.
 */
export default function VesselShelf({
  vessels,
  onChanged,
}: {
  vessels: Container[];
  onChanged: () => void;
}) {
  const units = useUnits();
  const [shapes, setShapes] = useState<GlassType[]>([]);
  const [draft, setDraft] = useState({ name: "", capacity_ml: 1000, low_ml: 0, out_ml: 0 });
  const [busy, setBusy] = useState(false);

  const loadShapes = useCallback(() => {
    fetchGlassTypes()
      .then(setShapes)
      .catch(() => {
        // The shapes are a convenience here, not the point of the card.
      });
  }, []);

  useEffect(loadShapes, [loadShapes]);

  const add = async () => {
    const name = draft.name.trim();
    if (!name) return toast.error("A shape needs a name");
    setBusy(true);
    try {
      await createGlassType(draft);
      setDraft({ name: "", capacity_ml: 1000, low_ml: 0, out_ml: 0 });
      loadShapes();
      toast.success(`${name} added`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  // Grouped by what they are, with the shapeless ones last: a bar that has
  // never named a shape still has jugs, and they should not vanish because
  // nobody filled in a form.
  const byShape = new Map<number, Container[]>();
  for (const vessel of vessels) {
    const key = vessel.type_id || 0;
    byShape.set(key, [...(byShape.get(key) ?? []), vessel]);
  }
  const shapeName = (id: number) => shapes.find((s) => s.id === id)?.name ?? "No shape";

  return (
    <>
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-lg">Vessels</CardTitle>
          <p className="text-muted-foreground text-xs">
            What each pump is drawing from. How full one is, is counted rather than measured — what
            went in, less what has been poured out. A tagged glass nobody has stood on a pump is on
            the glassware page instead.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          {vessels.length === 0 ? (
            <p className="text-muted-foreground text-sm">
              Nothing on the pumps. Pick one under “What is the next tap for?” above and tap the tag
              on the bottle going into it.
            </p>
          ) : (
            [...byShape.entries()].map(([typeId, group]) => (
              <div key={typeId} className="space-y-2">
                <p className="text-muted-foreground text-xs font-medium">
                  {shapeName(typeId)} · {group.length}
                </p>
                {group.map((vessel) => {
                  const full = percentFull(vessel);
                  return (
                    <div
                      key={vessel.id}
                      className="bg-card flex items-center gap-3 rounded-lg border p-3"
                    >
                      <Milk className="text-muted-foreground h-5 w-5 shrink-0" aria-hidden />
                      <span className="min-w-0 flex-1">
                        {/* The pump leads, because the shape is the heading
                            above and the pump is what tells two identical jars
                            apart when you are standing in front of them. The
                            tag number is how the machine does that, and it
                            trails. */}
                        <span className="block truncate text-sm font-medium">
                          {vessel.dispenser_id > 0
                            ? `Pump ${vessel.dispenser_id}`
                            : "Off the pumps"}
                          <span className="ml-2 text-xs font-normal opacity-60">
                            {vessel.label || vessel.nfc_uid}
                          </span>
                        </span>
                        <span className="text-muted-foreground block truncate text-xs">
                          {vessel.ingredient_name || "nothing named"}
                          {/* Nothing to report as left until something has
                              gone in: "0 of 828 ml" reads as empty rather
                              than as unanswered. */}
                          {vessel.capacity_ml > 0 &&
                            (full === null
                              ? ` · holds ${units.volume(vessel.capacity_ml)}`
                              : ` · ${units.volume(vessel.remaining_ml)} of ${units.volume(vessel.capacity_ml)}`)}
                        </span>
                        {/* The bar, because a number is a thing to read and a
                            bar is a thing to glance at -- and glancing is what
                            somebody restocking does. */}
                        {full !== null && (
                          <span className="mt-1 block h-1.5 w-full overflow-hidden rounded-sm bg-muted">
                            <span
                              className="block h-full rounded-sm bg-primary/70"
                              style={{ width: `${full}%` }}
                            />
                          </span>
                        )}
                      </span>
                      <span className="shrink-0 text-right">
                        <span className="block text-sm font-medium tabular-nums">
                          {full === null ? "--" : `${full}%`}
                        </span>
                      </span>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Retire ${vessel.label || vessel.nfc_uid}`}
                        onClick={async () => {
                          try {
                            await retireContainer(vessel.id);
                            toast.success("Out of use. Its tag is free again.");
                            onChanged();
                          } catch (err) {
                            toast.error((err as Error).message);
                          }
                        }}
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                  );
                })}
              </div>
            ))
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-lg">Shapes</CardTitle>
          <p className="text-muted-foreground text-xs">
            Said once, then stamped onto each vessel as its tag is tapped. The same list the glasses
            use — a mason jar is a glass when somebody drinks out of it. Re-measuring a shape leaves
            anything already entered alone.
          </p>
        </CardHeader>
        <CardContent className="space-y-2">
          {shapes.map((shape) => (
            <div key={shape.id} className="bg-card flex items-center gap-3 rounded-lg border p-3">
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium">{shape.name}</span>
                <span className="text-muted-foreground block text-xs">
                  {units.volume(shape.capacity_ml)}
                  {shape.low_ml > 0 && ` · low at ${units.volume(shape.low_ml)}`}
                  {shape.out_ml > 0 && ` · empty at ${units.volume(shape.out_ml)}`}
                  {shape.on_pump > 0 && ` · ${shape.on_pump} on the pumps`}
                </span>
              </span>
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Forget the ${shape.name} shape`}
                onClick={async () => {
                  try {
                    await deleteGlassType(shape.id);
                    toast.success(`${shape.name} forgotten. The vessels stay.`);
                    loadShapes();
                    onChanged();
                  } catch (err) {
                    toast.error((err as Error).message);
                  }
                }}
              >
                <Trash2 className="h-4 w-4" />
              </Button>
            </div>
          ))}

          <div className="flex flex-wrap items-end gap-2 pt-1">
            <label className="min-w-0 flex-1 space-y-1">
              <span className="text-xs font-medium">Name</span>
              <Input
                value={draft.name}
                placeholder="1 L Mason, 4 L Cambro..."
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              />
            </label>
            <label className="space-y-1">
              <span className="block text-xs font-medium">Holds</span>
              <div className="flex items-center gap-2">
                <VolumeInput
                  value={draft.capacity_ml}
                  aria-label={`Holds, in ${units.unit}`}
                  onCommit={(ml: number) => setDraft({ ...draft, capacity_ml: ml })}
                  className="w-24"
                />
                <span className="text-xs text-muted-foreground">{units.unit}</span>
              </div>
            </label>
            <label className="space-y-1">
              <span className="block text-xs font-medium">Low at</span>
              <div className="flex items-center gap-2">
                <VolumeInput
                  value={draft.low_ml}
                  aria-label={`Low at, in ${units.unit}`}
                  onCommit={(ml: number) => setDraft({ ...draft, low_ml: ml })}
                  className="w-24"
                />
                <span className="text-xs text-muted-foreground">{units.unit}</span>
              </div>
            </label>
            <Button size="sm" disabled={busy} onClick={() => void add()}>
              Add
            </Button>
          </div>
          <p className="text-muted-foreground text-xs">
            Low at 0 uses the house rule — a fifth of what it holds. Worth setting on a small
            vessel, where a fifth is under the dregs a tube cannot reach and it would go from full
            to empty with no warning in between.
          </p>
        </CardContent>
      </Card>
    </>
  );
}
