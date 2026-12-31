import { Link } from "react-router-dom";
import { memo } from "react";
import { inventory } from "@/lib/advisor";
import { useInventory } from "@/hooks/useInventory";
export const AdvisorHint = memo(function AdvisorHint() {
  const { data } = useInventory();
  if (!data) return null;
  const bar = inventory(data);
  const top = bar.suggestions("Variety", [], 1)[0];
  if (!top) return null;
  const ix = top.layout.findIndex((id, i) => id !== bar.current[i]);
  return (
    <Link
      to="/admin/optimize"
      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border bg-card p-4 text-sm"
    >
      <span>
        <strong>
          {bar.name(top.added[0])} · +{top.net} drinks
        </strong>{" "}
        —{" "}
        {bar.current[ix] ? "replace " + bar.name(bar.current[ix]) : "use slot " + data.slots[ix].id}
      </span>
      <span className="font-medium underline">Compare setups →</span>
    </Link>
  );
});
