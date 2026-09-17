import { Switch } from "@/components/ui/switch";
import NumberInput from "@/components/NumberInput";
import VolumeInput from "@/components/VolumeInput";
import { useUnits } from "@/hooks/useUnits";
import { alsoIn, formatVolume } from "@/lib/units";
import { Check } from "lucide-react";
import HintButton from "@/components/HintButton";
import { FIELD_CLASS } from "@/components/ui/input";
import { cn } from "@/lib/utils";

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
  disabled,
  because,
}: {
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (v: boolean) => void;
  /** Greyed out, with `because` saying why. Never applied to a switch that is
   *  already on: whatever the hardware is doing, turning something off has to
   *  stay possible, or a reader unplugged mid-party locks the setting on. */
  disabled?: boolean;
  because?: string;
}) {
  const stuck = Boolean(disabled) && !checked;

  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <span className="inline-flex items-center gap-1 text-sm">
          {label}
          {hint && <HintButton label={label} hint={hint} />}
        </span>
        {stuck && because && <p className="text-muted-foreground text-xs">{because}</p>}
      </div>
      <Switch checked={checked} onCheckedChange={onChange} disabled={stuck} className="shrink-0" />
    </div>
  );
}

export function NumberRow({
  label,
  hint,
  value,
  onChange,
  onCommit,
  step,
}: {
  label: string;
  hint?: string;
  value: number;
  onChange: (v: number) => void;
  /** Called when the field is done being edited, not on every keystroke. */
  onCommit?: (v: number) => void;
  /** For a figure counted in fractions -- a blood alcohol cutoff, say. The
   *  browser otherwise validates a number field against whole steps. */
  step?: number;
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <span className="inline-flex items-center gap-1 text-sm">
          {label}
          {hint && <HintButton label={label} hint={hint} />}
        </span>
      </div>
      {/* Saving per keystroke would store every prefix on the way -- a drink
          size of 1 and then 15 while someone types 150 -- and rewrite the card
          each time. Blur is when the number is actually meant. */}
      <NumberInput
        value={value}
        onChange={onChange}
        onCommit={onCommit}
        step={step}
        className={cn(FIELD_CLASS, "w-24 shrink-0 text-right")}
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
 * An amount of liquid, in whichever unit the bar reads.
 *
 * Stored in millilitres regardless -- that is what the pumps are calibrated in
 * and what every recipe is written in -- but edited in ounces when the bar is
 * set to ounces, because a settings page labelled "(ml)" under a switch that
 * says "oz" is simply wrong.
 *
 * The write is guarded rather than the unit avoided. 150 ml shows as 5.1 oz
 * and 5.1 oz stores as 151, so committing on every blur would walk a
 * calibrated pour size a millilitre at a time just by being clicked through.
 * Nothing is written unless the number on screen actually changed.
 */
export function VolumeRow({
  label,
  hint,
  value,
  onCommit,
}: {
  /** Without a unit in it: this adds the one the bar is reading. */
  label: string;
  hint?: string;
  /** Millilitres, as stored. */
  value: number;
  /** Given millilitres, and only when the displayed number changed. */
  onCommit: (ml: number) => void;
}) {
  const units = useUnits();
  const stored = alsoIn(value, units.metric);

  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <span className="inline-flex items-center gap-1 text-sm">
          {label} <span className="text-muted-foreground">({units.unit})</span>
          {hint && <HintButton label={label} hint={hint} />}
        </span>
      </div>
      <div className="shrink-0 text-right">
        <VolumeInput value={value} onCommit={onCommit} className="w-24 text-right" />
        {/* What the machine is actually told. A caption, not the field: an
            operator setting a pour should be able to see the number the pumps
            work in without having to edit in it. */}
        {stored && (
          <span className="block pt-0.5 text-xs tabular-nums text-muted-foreground">{stored}</span>
        )}
      </div>
    </div>
  );
}

/**
 * A size chosen from the usual measures, with a way out for anything else.
 *
 * The presets are stored in millilitres and labelled in whatever the bar
 * reads, so "1.5 oz" and "45 ml" are the same button on two different
 * machines and neither stores a number that drifts.
 */
export function PresetMlRow({
  label,
  hint,
  value,
  presets,
  onCommit,
}: {
  label: string;
  hint?: string;
  /** Millilitres, as stored. */
  value: number;
  /** Millilitres. Labelled here, so a page does not keep two lists. */
  presets: number[];
  onCommit: (ml: number) => void;
}) {
  const units = useUnits();
  // Within a millilitre counts as the same measure: 1 oz is 29.57 ml, and a
  // stored 30 should still light up the 1 oz button.
  const matched = presets.find((ml) => Math.abs(ml - value) <= 1);

  return (
    <div className="space-y-2">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <span className="inline-flex items-center gap-1 text-sm">
            {label}
            {hint && <HintButton label={label} hint={hint} />}
          </span>
        </div>
        <span className="shrink-0 text-sm tabular-nums text-muted-foreground">
          {formatVolume(value, units.metric)}
        </span>
      </div>
      <div className="flex flex-wrap gap-2">
        {presets.map((ml) => (
          <button
            key={ml}
            type="button"
            onClick={() => onCommit(ml)}
            className={
              "min-h-9 rounded-md border px-3 text-sm transition-colors " +
              (matched === ml
                ? "border-primary bg-secondary font-medium text-secondary-foreground"
                : "hover:bg-accent")
            }
          >
            {formatVolume(ml, units.metric)}
          </button>
        ))}
        <VolumeInput
          min={0}
          value={value}
          aria-label={`${label}, custom amount in ${units.unit}`}
          onCommit={onCommit}
          className={"w-20 px-2 text-right text-sm " + (matched ? "" : "border-primary")}
        />
        <span className="self-center text-xs text-muted-foreground">
          {matched ? `or set ${units.unit}` : units.unit}
        </span>
      </div>
    </div>
  );
}
