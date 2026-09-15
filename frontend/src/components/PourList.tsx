import type { PourEntry } from "@/types";
import { useUnits } from "@/hooks/useUnits";
import { GlassWater } from "lucide-react";

/**
 * Drinks poured, newest first.
 *
 * Shared by the Orders page and by somebody looking at their own evening,
 * because they are the same list read by different people -- and the moment
 * they are two components they start disagreeing about what a shot is called.
 */

/** A name for a pour that had no recipe behind it. */
function titleOf(pour: PourEntry): string {
  // Blank is not missing data: a pour with no recipe is a shot or a custom
  // mix, and the name column is what tells them apart from a drink.
  if (pour.drink_name) return pour.drink_name;
  const [only] = pour.ingredients;
  return pour.ingredients.length === 1 && only.name ? `${only.name}, neat` : "Custom mix";
}

function when(stamp: number): string {
  const d = new Date(stamp * 1000);
  const today = new Date().toDateString() === d.toDateString();
  const clock = d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  return today ? clock : `${d.toLocaleDateString()} ${clock}`;
}

export default function PourList({
  pours,
  showWho = false,
  showCost = false,
  empty = "Nothing poured yet.",
}: {
  pours: PourEntry[];
  /** The Orders page needs whose it was; your own evening does not. */
  showWho?: boolean;
  /** Only where somebody has priced the bottles; otherwise it is a column of
   *  blanks that looks like a fault. */
  showCost?: boolean;
  empty?: string;
}) {
  const units = useUnits();

  if (pours.length === 0) {
    return <p className="py-6 text-center text-sm text-muted-foreground">{empty}</p>;
  }

  return (
    <div className="space-y-2">
      {pours.map((pour) => (
        <div key={pour.id} className="bg-card flex items-start gap-3 rounded-lg border p-3">
          <GlassWater className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium">
              {titleOf(pour)}
              {pour.size_ml > 0 && (
                <span className="ml-2 text-xs font-normal text-muted-foreground">
                  {units.volume(pour.size_ml)}
                </span>
              )}
            </span>
            <span className="block truncate text-xs text-muted-foreground">
              {when(pour.time)}
              {showWho && (
                <>
                  <span aria-hidden> · </span>
                  {/* Nobody swiped. An ordinary thing, so it is said plainly
                      rather than left blank and looking like a fault. */}
                  {pour.user || "nobody in particular"}
                </>
              )}
              {pour.glass && (
                <>
                  <span aria-hidden> · </span>glass {pour.glass}
                </>
              )}
            </span>
            {pour.ingredients.length > 0 && (
              <span className="block truncate text-xs text-muted-foreground/80">
                {pour.ingredients
                  .map((i) => `${i.name || "something"} ${units.volume(i.ml)}`)
                  .join(" · ")}
              </span>
            )}
          </span>
          {showCost && (
            <span className="shrink-0 text-sm tabular-nums text-muted-foreground">
              {/* A dash, not a zero. An unpriced bottle and a free one are
                  different facts, and the screen must not pass one off as
                  the other. */}
              {pour.cost_known ? units.money(pour.cost) : "--"}
            </span>
          )}
        </div>
      ))}
    </div>
  );
}
