import { useState } from "react";
import type { VesselType } from "@/types";
import { useUnits } from "@/hooks/useUnits";
import { FIELD_CLASS } from "@/components/ui/input";
import ShapeDialog from "@/components/ShapeDialog";

/** The option that opens the dialog. Not an id any shape can have. */
const NEW = -1;

/**
 * Which shape a vessel is, with a way to say what a new shape is.
 *
 * A list rather than a row of buttons: a bar with a dozen shapes had a dozen
 * buttons wrapping across the page, and the one thing missing from them was
 * how to add the thirteenth -- that lived in a form further down, or on
 * another page entirely, depending on which kind of vessel you were holding.
 *
 * So the last entry makes one. Defining and choosing are the same act when the
 * crate in your hands is a shape the machine has never seen, and a dialog is
 * what lets the answer arrive without leaving the tag unread.
 *
 * The list itself belongs to the page, which is where it is fetched, kept
 * fresh and shown elsewhere. `onCreated` is how it hears about a new one.
 */
export default function ShapeSelect({
  shapes,
  value,
  onChange,
  onCreated,
  id,
  inMl,
  noneLabel = "No shape",
  "aria-label": ariaLabel = "Shape",
}: {
  shapes: VesselType[];
  /** 0 for none chosen. */
  value: number;
  onChange: (id: number) => void;
  /** A shape was just made. Selected here; the page re-reads its own list. */
  onCreated?: (shape: VesselType) => void;
  id?: string;
  /**
   * Millilitres, because this one is choosing the shape of a *bottle*.
   *
   * A shape is neutral -- the same table names a rocks glass and a mason jar
   * -- so which unit it reads in is a fact about the screen asking, not about
   * the shape. Off the glassware page it is what a guest gets told, and in a
   * bottle's dialog it is a number off a label. See `units.bottle`.
   */
  inMl?: boolean;
  noneLabel?: string;
  "aria-label"?: string;
}) {
  const units = useUnits();
  const [adding, setAdding] = useState(false);

  return (
    <>
      <select
        id={id}
        className={FIELD_CLASS}
        aria-label={ariaLabel}
        value={value}
        onChange={(e) => {
          const next = Number(e.target.value);
          if (next === NEW) setAdding(true);
          else onChange(next);
        }}
      >
        <option value={0}>{noneLabel}</option>
        {shapes.map((shape) => (
          <option key={shape.id} value={shape.id}>
            {shape.name}
            {shape.capacity_ml
              ? ` · ${inMl ? units.bottle(shape.capacity_ml) : units.volume(shape.capacity_ml)}`
              : ""}
          </option>
        ))}
        <option value={NEW}>New shape…</option>
      </select>

      {adding && (
        <ShapeDialog
          inMl={inMl}
          onClose={() => setAdding(false)}
          onCreated={(shape) => {
            // Chosen as well as made: somebody naming a shape while holding
            // the crate meant to put the crate in it.
            onChange(shape.id);
            onCreated?.(shape);
          }}
        />
      )}
    </>
  );
}
