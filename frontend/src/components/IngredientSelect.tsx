import { useMemo } from "react";
import { selectGroups } from "@/lib/ingredientTree";
import type { Ingredient } from "@/types";

interface Props {
  list: Ingredient[];
  value: number;
  onChange: (id: number) => void;
  /** Shown as the zero option; blank means the choice is required. */
  emptyLabel?: string;
  id?: string;
  "aria-label"?: string;
  className?: string;
}

/** Pick an ingredient from the tree, grouped by what holds it. */
export default function IngredientSelect({
  list,
  value,
  onChange,
  emptyLabel = "-- None --",
  className,
  ...rest
}: Props) {
  const groups = useMemo(() => selectGroups(list), [list]);

  return (
    <select
      {...rest}
      value={value}
      onChange={(e) => onChange(Number(e.target.value))}
      className={
        className ??
        "flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-base shadow-xs focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
      }
    >
      <option value={0}>{emptyLabel}</option>
      {groups.map((group) => (
        <optgroup key={group.label} label={group.label}>
          {group.options.map((option) => (
            <option key={option.id} value={option.id}>
              {option.label}
            </option>
          ))}
        </optgroup>
      ))}
    </select>
  );
}
