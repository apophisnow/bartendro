import { Switch } from "@/components/ui/switch";
import NumberInput from "@/components/NumberInput";
import { Check } from "lucide-react";

export function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <label className="text-sm font-medium">{label}</label>
      {children}
    </div>
  );
}

export function SwitchRow({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <span className="text-sm">{label}</span>
        {hint && <p className="pt-0.5 text-xs text-muted-foreground">{hint}</p>}
      </div>
      <Switch checked={checked} onCheckedChange={onChange} className="shrink-0" />
    </div>
  );
}

export function NumberRow({
  label,
  hint,
  value,
  onChange,
  onCommit,
}: {
  label: string;
  hint?: string;
  value: number;
  onChange: (v: number) => void;
  /** Called when the field is done being edited, not on every keystroke. */
  onCommit?: (v: number) => void;
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <span className="text-sm">{label}</span>
        {hint && <p className="pt-0.5 text-xs text-muted-foreground">{hint}</p>}
      </div>
      {/* Saving per keystroke would store every prefix on the way -- a drink
          size of 1 and then 15 while someone types 150 -- and rewrite the card
          each time. Blur is when the number is actually meant. */}
      <NumberInput
        value={value}
        onChange={onChange}
        onCommit={onCommit}
        className="flex h-9 w-24 shrink-0 rounded-md border border-input bg-transparent px-3 py-1 text-right text-base shadow-xs focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
      />
    </div>
  );
}

/** Replaces a save button on pages that write as you go. */
export function SaveStatus({ saving, savedAt }: { saving: boolean; savedAt: number }) {
  return (
    <div className="flex h-5 items-center justify-end text-xs text-muted-foreground">
      {saving ? (
        <span>Saving...</span>
      ) : savedAt ? (
        <span className="flex items-center gap-1">
          <Check className="h-3 w-3" />
          Saved
        </span>
      ) : (
        <span>Changes save automatically</span>
      )}
    </div>
  );
}

/**
 * A size chosen from the usual measures, with a way out for anything else.
 *
 * Stored in millilitres whatever is shown, because that is what the machine
 * pours in -- the presets are the conversions, so picking "1.5 oz" stores 44
 * rather than a number that drifts on every round trip.
 */
export function PresetMlRow({
  label,
  hint,
  value,
  metric,
  presets,
  onCommit,
}: {
  label: string;
  hint?: string;
  value: number;
  metric: boolean;
  /** ml, with the caption to show for each. */
  presets: { ml: number; label: string }[];
  onCommit: (ml: number) => void;
}) {
  // Within a millilitre counts as the same measure: 1 oz is 29.57 ml, and a
  // stored 30 should still light up the 1 oz button.
  const matched = presets.find((p) => Math.abs(p.ml - value) <= 1);

  return (
    <div className="space-y-2">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <span className="text-sm">{label}</span>
          {hint && <p className="pt-0.5 text-xs text-muted-foreground">{hint}</p>}
        </div>
        <span className="shrink-0 text-sm tabular-nums text-muted-foreground">{value} ml</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {presets.map((p) => (
          <button
            key={p.ml}
            type="button"
            onClick={() => onCommit(p.ml)}
            className={
              "min-h-9 rounded-md border px-3 text-sm transition-colors " +
              (matched?.ml === p.ml
                ? "border-primary bg-secondary font-medium text-secondary-foreground"
                : "hover:bg-accent")
            }
          >
            {p.label}
          </button>
        ))}
        <input
          type="number"
          min={1}
          value={value}
          aria-label={`${label}, custom amount in millilitres`}
          onChange={(e) => onCommit(Number(e.target.value))}
          className={
            "h-9 w-20 rounded-md border border-input bg-transparent px-2 text-right text-sm shadow-xs focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring " +
            (matched ? "" : "border-primary")
          }
        />
        <span className="self-center text-xs text-muted-foreground">
          {matched ? "or set ml" : metric ? "custom" : "custom ml"}
        </span>
      </div>
    </div>
  );
}
