import { useState } from "react";
import defaultStrengths from "../../../ui/catalog/ingredients.json";
import { toast } from "sonner";
import { mergeProducts } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { substitutesUnder } from "@/lib/ingredientTree";
import type { Ingredient, Drink } from "@/types";
import { Button } from "@/components/ui/button";

export function IngredientHealth({
  list,
  drinks,
  loaded,
  refresh,
}: {
  list: Ingredient[];
  drinks: Drink[];
  loaded: Set<number>;
  refresh: () => void;
}) {
  const [source, from] = useState(0),
    [target, to] = useState(0);
  const { isAdmin } = useAuth();
  const byId = new Map(list.map((i) => [i.id, i]));
  const issues = new Map<string, string[]>();
  const note = (group: string, text: string) =>
    issues.set(group, [...(issues.get(group) ?? []), text]);
  const strengths = new Map(Object.entries(defaultStrengths));
  const names = new Map<string, string>();
  const counts = new Map<number, string[]>();
  for (const i of list) {
    const key = i.name
      .normalize("NFD")
      .toLowerCase()
      .replace(/[^a-z0-9]/g, "");
    if (names.has(key)) note("Possible duplicates", names.get(key) + " / " + i.name);
    names.set(key, i.name);
    if (
      !["", "generic", "mother nature", "homemade"].includes(i.brand?.trim().toLowerCase() ?? "") &&
      !i.parent_id
    )
      note("Branded products without a category", i.name);
    if (i.abv > 100 || i.abv < 0 || (i.type === 1 && !i.abv))
      note("Check strength", i.name + " · " + i.abv + "%");
    const reference = strengths.get(i.name.trim());
    if (reference !== undefined && Math.abs(reference - i.abv) >= 5)
      note(
        "Verify against bottle labels",
        i.name + " · " + i.abv + "% recorded, " + reference + "% catalog estimate"
      );
    const products = substitutesUnder(list, i.id);
    const matches = drinks.filter((d) =>
      d.ingredients.some(
        (l) =>
          l.ingredient_id === i.id ||
          l.choice?.preferred === i.id ||
          l.choice?.alternatives?.includes(i.id) ||
          l.choice?.guest_alternatives?.includes(i.id)
      )
    );
    counts.set(
      i.id,
      matches.map((d) => d.name)
    );
    if (
      !i.parent_id &&
      !products.length &&
      matches.length &&
      !i.external &&
      (!i.brand?.trim() || i.brand.trim().toLowerCase() === "generic")
    )
      note("Unclassified ingredients with no approved products", i.name);
    for (const d of matches) {
      for (const line of d.ingredients.filter((l) => l.ingredient_id === i.id)) {
        if (line.choice?.preferred && !products.some((p) => p.id === line.choice?.preferred))
          note("Invalid preferences", d.name + " · " + i.name);
        if (
          [...(line.choice?.alternatives ?? []), ...(line.choice?.guest_alternatives ?? [])].some(
            (k) => !byId.has(k) || products.some((p) => p.id === k)
          )
        )
          note("Conflicting alternatives", d.name + " · " + i.name);
        if (
          i.parent_id &&
          i.can_substitute &&
          !line.choice?.preferred &&
          !line.choice?.guest_alternatives?.length
        )
          note(
            "Review specific requirements",
            d.name +
              " · " +
              i.name +
              " could prefer this product under " +
              byId.get(i.parent_id)?.name
          );
        if (line.role === "missing" && line.choice?.mode !== "exact") {
          const options = list.filter(
            (p) =>
              loaded.has(p.id) &&
              (p.parent_id === i.id ||
                i.parent_id === p.id ||
                (i.parent_id && p.parent_id === i.parent_id))
          );
          if (options.length)
            note(
              "Loaded alternatives to review",
              d.name + " needs " + i.name + " · review " + options.map((p) => p.name).join(", ")
            );
        }
      }
    }
  }
  async function merge() {
    if (
      !confirm(
        "Move recipe references from " +
          byId.get(source)?.name +
          " to " +
          byId.get(target)?.name +
          " and retire the duplicate? The target keeps its settings and photos. Historical pours retain their original product."
      )
    )
      return;
    try {
      await mergeProducts(source, target);
      from(0);
      to(0);
      refresh();
      toast.success("Duplicate retired");
    } catch (e) {
      toast.error((e as Error).message);
    }
  }
  return (
    <details className="rounded-xl border bg-card p-4 text-sm">
      <summary className="cursor-pointer font-semibold">
        Ingredient health · {list.length} ingredients · {drinks.length} recipes
      </summary>
      <p className="my-3 text-muted-foreground">
        Review suggestions before changing the tree. Similar names and shared categories do not
        authorize substitutions.
      </p>
      {[...issues].map(([title, rows]) => (
        <details key={title} className="border-t py-2">
          <summary className="cursor-pointer">
            {title} · {rows.length}
          </summary>
          <ul className="max-h-60 overflow-y-auto">
            {rows.map((r, n) => (
              <li key={n} className="py-1">
                {r}
              </li>
            ))}
          </ul>
        </details>
      ))}
      <details className="border-t py-2">
        <summary className="cursor-pointer">Recipe references and stock</summary>
        {list.map((i) => (
          <p key={i.id} className="py-1">
            <strong>
              {i.name} · {counts.get(i.id)?.length}
              {loaded.has(i.id) ? " · loaded" : ""}
            </strong>{" "}
            {counts.get(i.id)?.join(", ")}
          </p>
        ))}
      </details>
      {isAdmin && (
        <details className="border-t py-2">
          <summary className="cursor-pointer">Merge duplicate ingredients</summary>
          <p className="my-2">
            Only merge identical products. Detach the duplicate from stock, blends and preferences
            first. The retained product keeps its settings.
          </p>
          <div className="flex flex-wrap gap-2">
            {[
              { name: "Retire", id: source, set: from },
              { name: "Keep", id: target, set: to },
            ].map((x) => (
              <label key={x.name}>
                {x.name}{" "}
                <select
                  className="rounded border bg-background p-2"
                  value={x.id}
                  onChange={(e) => x.set(+e.target.value)}
                >
                  <option value={0}>Select product</option>
                  {list.map((i) => (
                    <option key={i.id} value={i.id}>
                      {i.name} · #{i.id}
                    </option>
                  ))}
                </select>
              </label>
            ))}
            <Button disabled={!source || !target || source === target} onClick={merge}>
              Review merge
            </Button>
          </div>
          {source > 0 && (
            <p className="mt-2">Affected recipes · {counts.get(source)?.join(", ") || "None"}</p>
          )}
        </details>
      )}
    </details>
  );
}
