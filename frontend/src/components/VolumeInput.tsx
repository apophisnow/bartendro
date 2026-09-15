import NumberInput from "@/components/NumberInput";
import { useUnits } from "@/hooks/useUnits";
import { toDisplayVolume, volumeEdit } from "@/lib/units";
import { cn } from "@/lib/utils";

/** The app's ordinary field styling, so a volume box looks like every other. */
export const FIELD_CLASS =
  "flex h-9 w-full min-w-0 rounded-md border border-input bg-transparent px-3 py-1 " +
  "text-base shadow-xs outline-none transition-[color,box-shadow] md:text-sm " +
  "focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 " +
  "disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50";

/**
 * An amount of liquid, stored in millilitres and typed in whatever the bar
 * reads.
 *
 * Every volume anybody edits goes through here, which is the point: the
 * previous arrangement had each field decide for itself whether to honour the
 * unit setting, and most of them decided not to.
 *
 * The one piece of care is that nothing is written unless the number on screen
 * changed. 150 ml shows as 5.1 oz and 5.1 oz stores as 151, so a field that
 * committed on every blur would walk a calibrated pour size a millilitre at a
 * time just by being tabbed through. Typing 5.2 still means 5.2.
 */
export default function VolumeInput({
  value,
  onCommit,
  id,
  min,
  className,
  "aria-label": ariaLabel,
}: {
  /** Millilitres, as stored. */
  value: number;
  /** Given millilitres, and only when the displayed number actually changed. */
  onCommit: (ml: number) => void;
  id?: string;
  min?: number;
  className?: string;
  "aria-label"?: string;
}) {
  const units = useUnits();
  const shown = toDisplayVolume(value, units.metric);

  return (
    <NumberInput
      id={id}
      min={min}
      value={shown}
      aria-label={ariaLabel}
      // Per-keystroke changes stay inside the field. Nothing outside wants a
      // half-typed number, and converting one would read 5 ml on the way to
      // 5.1 oz.
      onChange={() => undefined}
      onCommit={(typed) => {
        const next = volumeEdit(typed, value, units.metric);
        if (next !== null) onCommit(next);
      }}
      className={cn(FIELD_CLASS, className)}
    />
  );
}
