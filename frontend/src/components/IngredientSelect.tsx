import { useMemo } from "react";
import { selectGroups } from "@/lib/ingredientTree";
import type { Ingredient } from "@/types";
import { FIELD_CLASS } from "@/components/ui/input";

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
      className={className ?? FIELD_CLASS}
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
