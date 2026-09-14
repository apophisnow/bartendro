import { ROOT, childrenOf } from "./ingredientTree";
import type { Ingredient } from "@/types";

/**
 * Turning sort-key names back into names.
 *
 * A flat list could only be grouped by making the name do it: "Vermouth,
 * Sweet" sorts next to "Vermouth, Dry" and that was the whole point. The tree
 * groups now, so the name is free to read the way someone would say it --
 * "Sweet Vermouth" -- with the category word kept where English wants it and
 * dropped where it does not.
 *
 * Every proposal is a suggestion. "Blue Raspberry Mix, Rose's" is a brand, not
 * a category, and no rule here can tell that from "Vermouth, Sweet" -- which
 * is why nothing applies without being looked at first.
 */

/** "Vermouth, Sweet" -> head "Vermouth", tail "Sweet". Non-greedy: first comma wins. */
const SORT_KEY = /^(.+?),\s*(.+)$/;

export interface Proposal {
  id: number;
  /** The name as it stands. */
  from: string;
  /** The name as proposed; editable before anything is written. */
  to: string;
  /** Existing category to file under. ROOT means none. */
  parentId: number;
  /** A category that would have to be created first; blank when parentId is used. */
  createParent: string;
  /** Nothing but stray whitespace to fix. */
  trimOnly: boolean;
  /** The brand, trimmed. */
  brand: string;
}

export function proposeTidy(list: Ingredient[]): Proposal[] {
  const byName = new Map(list.map((i) => [i.name.trim().toLowerCase(), i]));
  const out: Proposal[] = [];

  for (const item of list) {
    const name = item.name.trim();
    const brand = (item.brand ?? "").trim();
    const whitespace = name !== item.name || brand !== (item.brand ?? "");

    const match = SORT_KEY.exec(name);
    // A name that is already grouping things is not a sort key waiting to be
    // read back -- whoever filed bottles under it meant that name.
    if (!match || childrenOf(list, item.id).length > 0) {
      if (whitespace) {
        out.push({
          id: item.id,
          from: item.name,
          to: name,
          parentId: item.parent_id || ROOT,
          createParent: "",
          trimOnly: true,
          brand,
        });
      }
      continue;
    }

    const [, head, tail] = match;
    const existing = byName.get(head.toLowerCase());

    out.push({
      id: item.id,
      from: item.name,
      // "Vermouth, Sweet" -> "Sweet Vermouth". Where the tail is a product
      // name rather than a description this reads oddly on purpose: it is
      // easier to delete the trailing word than to invent the whole name.
      to: `${tail} ${head}`.replace(/\s+/g, " ").trim(),
      parentId: existing && existing.id !== item.id ? existing.id : ROOT,
      createParent: existing && existing.id !== item.id ? "" : head,
      trimOnly: false,
      brand,
    });
  }

  return out;
}

/** The categories a run of proposals would have to create, each named once. */
export function categoriesToCreate(proposals: Proposal[]): string[] {
  const seen = new Map<string, string>();
  for (const p of proposals) {
    if (p.createParent) seen.set(p.createParent.toLowerCase(), p.createParent);
  }
  return [...seen.values()];
}
