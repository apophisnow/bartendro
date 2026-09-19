import { Switch } from "@/components/ui/switch";
import NumberInput from "@/components/NumberInput";
import VolumeInput from "@/components/VolumeInput";
import { useUnits } from "@/hooks/useUnits";
import { alsoIn, formatVolume } from "@/lib/units";
import { Check } from "lucide-react";
import HintButton from "@/components/HintButton";
import { FIELD_CLASS } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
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
  unit,
  onChange,
  onCommit,
  step,
}: {
  label: string;
  hint?: string;
  value: number;
  /**
   * What the number is counted in, shown beside the field rather than bolted
   * onto the label.
   *
   * "Darken (%)" is a label doing two jobs: naming the setting and describing
   * the box next to it. The unit belongs to the box -- it is what you are
   * about to type into -- and moving it there leaves the label as the name of
   * one thing, which is also how the volume rows below have always done it.
   */
  unit?: string;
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
      <div className="flex shrink-0 items-center gap-2">
        {/* Saving per keystroke would store every prefix on the way -- a drink
            size of 1 and then 15 while someone types 150 -- and rewrite the
            card each time. Blur is when the number is actually meant. */}
        <NumberInput
          value={value}
          onChange={onChange}
          onCommit={onCommit}
          step={step}
          aria-label={unit ? `${label}, in ${unit}` : label}
          className={cn(FIELD_CLASS, "w-24 shrink-0 text-right")}
        />
        {/* No fixed width. A span wide enough for "seconds" leaves "%" sitting
            at the left of it, which reads as the row failing to reach the edge
            the switches above it reach. */}
        {unit && <span className="text-xs text-muted-foreground">{unit}</span>}
      </div>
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
  /** Without a unit in it: this puts the one the bar is reading by the box. */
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
          {label}
          {hint && <HintButton label={label} hint={hint} />}
        </span>
      </div>
      <div className="shrink-0 text-right">
        <div className="flex items-center gap-2">
          <VolumeInput
            value={value}
            onCommit={onCommit}
            aria-label={`${label}, in ${units.unit}`}
            className="w-24 text-right"
          />
          <span className="text-xs text-muted-foreground">{units.unit}</span>
        </div>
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
        {/* The unit, and only the unit. "or set oz" was a label doing two
            jobs -- naming what the box takes and explaining that it is there
            -- and the box already looks like a box. */}
        <span className="self-center text-xs text-muted-foreground">{units.unit}</span>
      </div>
    </div>
  );
}

/**
 * One colour, and a way back to not having chosen one.
 *
 * The swatch is a native colour input, which is worth having rather than
 * fighting: it is the picker the operator's own device already knows how to
 * show, which on a tablet is a full-screen wheel and on a laptop is the system
 * one. A hex field beside it would be a second way to say the same thing and a
 * second thing to keep in step.
 *
 * "Default" is not the same as any particular colour, which is why it is a
 * button and not a swatch value. An empty setting means the shipped theme --
 * two of them, since light and dark ship different greys -- and no single hex
 * can say that.
 */
export function ColorRow({
  label,
  hint,
  value,
  fallback,
  onChange,
  onCommit,
}: {
  label: string;
  hint?: string;
  /** `#rrggbb`, or empty for "whatever the theme says". */
  value: string;
  /** What the swatch shows while nothing has been chosen. */
  fallback: string;
  /** Every colour the finger passes over. Repaints; does not save. */
  onChange: (v: string) => void;
  /** The one they settled on. */
  onCommit: (v: string) => void;
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <span className="inline-flex items-center gap-1 text-sm">
          {label}
          {hint && <HintButton label={label} hint={hint} />}
        </span>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        {value && (
          <Button variant="ghost" size="sm" onClick={() => onCommit("")}>
            Default
          </Button>
        )}
        {/* Two handlers, for the same reason NumberRow has two: dragging across
            a colour wheel fires one event per pixel, and each one would be a
            row written to the options table. The drag repaints the machine so
            the operator can see what they are choosing; the blur is what
            saves it. */}
        <input
          type="color"
          aria-label={label}
          value={value || fallback}
          onChange={(e) => onChange(e.target.value)}
          onBlur={(e) => onCommit(e.target.value)}
          className="h-8 w-14 cursor-pointer rounded-md border bg-transparent p-0.5"
        />
      </div>
    </div>
  );
}

/**
 * One setting with three or four answers, as a row of buttons.
 *
 * For a choice that was two switches and a rule about which of them wins.
 * Two booleans can say four things and a setting with three meanings has a
 * fourth state that has to be explained away in a tooltip -- which is what
 * "takes precedence when both are on" was. Buttons can only be in one of
 * them, so the rule stops needing to exist.
 *
 * The same shape as the oz/ml and currency pickers a few rows up, which are
 * still written out by hand. Worth folding into this if either grows a third
 * option.
 */
export function ChoiceRow<T extends string>({
  label,
  hint,
  value,
  choices,
  onChange,
}: {
  label: string;
  hint?: string;
  value: T;
  choices: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <span className="inline-flex items-center gap-1 text-sm">
          {label}
          {hint && <HintButton label={label} hint={hint} />}
        </span>
      </div>
      <div className="flex shrink-0 gap-2">
        {choices.map((choice) => (
          <Button
            key={choice.value}
            type="button"
            size="sm"
            variant={value === choice.value ? "default" : "secondary"}
            onClick={() => onChange(choice.value)}
          >
            {choice.label}
          </Button>
        ))}
      </div>
    </div>
  );
}
