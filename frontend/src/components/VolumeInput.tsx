import NumberInput from "@/components/NumberInput";
import { useUnits } from "@/hooks/useUnits";
import { toDisplayVolume, volumeEdit } from "@/lib/units";
import { cn } from "@/lib/utils";
import { FIELD_CLASS } from "@/components/ui/input";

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
  alwaysMl,
  className,
  "aria-label": ariaLabel,
}: {
  /** Millilitres, as stored. */
  value: number;
  /** Given millilitres, and only when the displayed number actually changed. */
  onCommit: (ml: number) => void;
  id?: string;
  min?: number;
  /**
   * Type this one in millilitres whatever the bar reads.
   *
   * For the size of a bought bottle, which is a number printed on the label:
   * 750, 1000, 375. In ounces those are 25.4, 33.8 and 12.7 -- figures nobody
   * has ever seen on a bottle, that have to be rounded to be typed, and that
   * round back to 751 and 999. The unit setting is about how the bar reads a
   * drink; this is a fact about a bottle, and it is metric everywhere.
   */
  alwaysMl?: boolean;
  className?: string;
  "aria-label"?: string;
}) {
  const units = useUnits();
  const metric = alwaysMl || units.metric;
  const shown = toDisplayVolume(value, metric);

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
        const next = volumeEdit(typed, value, metric);
        if (next !== null) onCommit(next);
      }}
      className={cn(FIELD_CLASS, className)}
    />
  );
}
