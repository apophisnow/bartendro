import { useMemo, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ROOT, pathOf } from "@/lib/ingredientTree";
import { categoriesToCreate, type Proposal } from "@/lib/tidyNames";
import type { Ingredient } from "@/types";

const SELECT_CLASS =
  "h-9 rounded-md border border-input bg-transparent px-2 text-sm shadow-xs focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";

/** Where a row would be filed: an existing category, a new one, or nowhere. */
type Destination = { kind: "root" } | { kind: "id"; id: number } | { kind: "new"; name: string };

const keyOf = (d: Destination) =>
  d.kind === "new" ? `new:${d.name}` : `${d.kind}:${d.kind === "id" ? d.id : ""}`;

interface Props {
  list: Ingredient[];
  proposals: Proposal[];
  onClose: () => void;
  /** Create a category and answer with its id. */
  onCreateCategory: (name: string) => Promise<number>;
  /** Write one ingredient's new name, brand and parent. */
  onApplyRow: (item: Ingredient, name: string, brand: string, parentId: number) => Promise<void>;
  onDone: () => void;
}

/**
 * Turning the old sort-key names into names, a row at a time.
 *
 * Nothing here applies on its own. The rule that reads "Vermouth, Sweet" as a
 * category and a description reads "Blue Raspberry Mix, Rose's" the same way
 * and is wrong about it, and no amount of tightening the rule fixes that --
 * so the proposals are shown, edited and skipped rather than trusted.
 */
export default function TidyNamesPanel({
  list,
  proposals,
  onClose,
  onCreateCategory,
  onApplyRow,
  onDone,
}: Props) {
  const renames = useMemo(() => proposals.filter((p) => !p.trimOnly), [proposals]);
  const trims = useMemo(() => proposals.filter((p) => p.trimOnly), [proposals]);
  const byId = useMemo(() => new Map(list.map((i) => [i.id, i])), [list]);

  const [skipped, setSkipped] = useState<Set<number>>(new Set());
  const [names, setNames] = useState<Map<number, string>>(
    () => new Map(renames.map((p) => [p.id, p.to]))
  );
  const [where, setWhere] = useState<Map<number, string>>(
    () =>
      new Map(
        renames.map((p) => [
          p.id,
          keyOf(
            p.createParent
              ? { kind: "new", name: p.createParent }
              : p.parentId
                ? { kind: "id", id: p.parentId }
                : { kind: "root" }
          ),
        ])
      )
  );
  const [doTrims, setDoTrims] = useState(true);
  const [busy, setBusy] = useState(false);

  const included = renames.filter((p) => !skipped.has(p.id));

  // Only the categories still wanted by a row somebody has not skipped.
  const willCreate = useMemo(() => {
    const wanted = new Set(
      included
        .map((p) => where.get(p.id))
        .filter((k): k is string => Boolean(k?.startsWith("new:")))
    );
    return categoriesToCreate(proposals).filter((name) => wanted.has(`new:${name}`));
  }, [included, where, proposals]);

  // Any ingredient can hold others, so any of them is a possible home. The
  // full path is the label, since a bare "Citrus" would be two of them.
  const destinations = useMemo(
    () =>
      list
        .map((i) => ({
          id: i.id,
          label: [...pathOf(list, i.id), i].map((n) => n.name).join(" / "),
        }))
        .sort((a, b) => a.label.localeCompare(b.label)),
    [list]
  );

  const apply = async () => {
    setBusy(true);
    let done = 0;
    try {
      // Categories first: a row cannot be filed under one that does not exist
      // yet, and several rows may be waiting on the same one.
      const created = new Map<string, number>();
      for (const name of willCreate) {
        created.set(name, await onCreateCategory(name));
      }

      for (const p of included) {
        const item = byId.get(p.id);
        if (!item) continue;
        const key = where.get(p.id) ?? "root";
        const parentId = key.startsWith("new:")
          ? (created.get(key.slice(4)) ?? ROOT)
          : key.startsWith("id:")
            ? Number(key.slice(3))
            : ROOT;
        await onApplyRow(item, (names.get(p.id) ?? p.to).trim(), p.brand, parentId);
        done += 1;
      }

      if (doTrims) {
        for (const p of trims) {
          const item = byId.get(p.id);
          if (!item) continue;
          await onApplyRow(item, p.to, p.brand, item.parent_id || ROOT);
          done += 1;
        }
      }

      toast.success(`Tidied ${done} ingredient${done === 1 ? "" : "s"}`);
      onDone();
    } catch (err) {
      // Each row is its own write, so a failure partway leaves the ones before
      // it done. Re-opening the panel re-reads the tree and proposes only what
      // is still untidy, so the fix is to run it again.
      toast.error(`${(err as Error).message} -- ${done} applied, the rest unchanged`);
      onDone();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4 rounded-md border bg-muted/30 px-3 py-4">
      <div>
        <div className="font-medium">Tidy names</div>
        <p className="pt-0.5 text-sm text-muted-foreground">
          These names were written to sort next to each other in a flat list. The tree groups them
          now, so they can read the way you would say them. Edit anything that comes out wrong, and
          uncheck anything that was never a category.
        </p>
      </div>

      <div className="space-y-3">
        {renames.map((p) => {
          const off = skipped.has(p.id);
          return (
            <div
              key={p.id}
              className={`space-y-2 rounded-md border bg-background px-3 py-2 ${off ? "opacity-50" : ""}`}
            >
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={!off}
                  className="h-4 w-4 accent-primary"
                  onChange={() =>
                    setSkipped((prev) => {
                      const next = new Set(prev);
                      if (!next.delete(p.id)) next.add(p.id);
                      return next;
                    })
                  }
                />
                <span className="text-muted-foreground line-through">{p.from}</span>
              </label>
              <div className="flex flex-wrap items-center gap-2 pl-6">
                <Input
                  value={names.get(p.id) ?? p.to}
                  disabled={off}
                  aria-label={`New name for ${p.from}`}
                  onChange={(e) => setNames((prev) => new Map(prev).set(p.id, e.target.value))}
                  className="h-9 min-w-44 flex-1"
                />
                <span className="text-xs text-muted-foreground">under</span>
                <select
                  className={SELECT_CLASS}
                  disabled={off}
                  aria-label={`Category for ${p.from}`}
                  value={where.get(p.id) ?? "root:"}
                  onChange={(e) => setWhere((prev) => new Map(prev).set(p.id, e.target.value))}
                >
                  <option value="root:">Top level</option>
                  {p.createParent && (
                    <option value={`new:${p.createParent}`}>{p.createParent} (new)</option>
                  )}
                  {destinations.map((c) => (
                    <option key={c.id} value={`id:${c.id}`}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          );
        })}
      </div>

      {trims.length > 0 && (
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            checked={doTrims}
            onChange={() => setDoTrims((v) => !v)}
            className="mt-0.5 h-4 w-4 accent-primary"
          />
          <span>
            Trim stray spaces from {trims.length} more{" "}
            {trims.length === 1 ? "name or brand" : "names and brands"}
            <span className="block text-xs text-muted-foreground">
              Nothing visible changes; it stops two spellings of the same word sorting apart.
            </span>
          </span>
        </label>
      )}

      <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
        <span className="mr-auto text-xs text-muted-foreground">
          {included.length} rename{included.length === 1 ? "" : "s"}
          {willCreate.length > 0 &&
            `, ${willCreate.length} new categor${willCreate.length === 1 ? "y" : "ies"}: ${willCreate.join(", ")}`}
        </span>
        <Button variant="ghost" onClick={onClose} disabled={busy}>
          Cancel
        </Button>
        <Button
          onClick={apply}
          disabled={busy || (included.length === 0 && !(doTrims && trims.length > 0))}
        >
          {busy ? "Applying..." : "Apply"}
        </Button>
      </div>
    </div>
  );
}
