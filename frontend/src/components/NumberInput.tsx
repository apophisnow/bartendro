import { useState } from "react";

interface Props {
  value: number;
  onChange: (value: number) => void;
  /** Called when the field is done being edited, for fields that save as you go. */
  onCommit?: (value: number) => void;
  min?: number;
  max?: number;
  step?: number;
  id?: string;
  className?: string;
  "aria-label"?: string;
}

/**
 * A number field you can actually clear.
 *
 * A controlled number input bound straight to a number can never be empty:
 * deleting the last digit reads back as 0, the 0 reappears in the box, and the
 * next keystroke lands beside it -- so typing 40 into a field showing 0 gets
 * you 400 or 040 depending on where the cursor was.
 *
 * The text is kept here while it is being edited and only turned back into a
 * number on the way out, which is what lets the box be briefly empty. Focusing
 * selects what is there, so overtyping a small number is one gesture.
 */
export default function NumberInput({ value, onChange, onCommit, ...rest }: Props) {
  const [text, setText] = useState(() => String(value));
  const [lastValue, setLastValue] = useState(value);
  // State rather than a ref, because the sync below runs during render and a
  // ref cannot be read there.
  const [editing, setEditing] = useState(false);

  // Follow a change made elsewhere -- options arriving from the machine, or a
  // different row being opened -- but never over the top of someone typing.
  if (value !== lastValue) {
    setLastValue(value);
    if (!editing) setText(String(value));
  }

  return (
    <input
      {...rest}
      type="number"
      value={text}
      onFocus={(e) => {
        setEditing(true);
        e.target.select();
      }}
      onChange={(e) => {
        setText(e.target.value);
        const parsed = Number(e.target.value);
        // An empty box means zero to everything downstream, but stays empty on
        // screen: replacing it with "0" is exactly the behaviour being fixed.
        onChange(e.target.value === "" || !Number.isFinite(parsed) ? 0 : parsed);
      }}
      onBlur={(e) => {
        setEditing(false);
        const parsed = Number(e.target.value);
        const settled = e.target.value === "" || !Number.isFinite(parsed) ? 0 : parsed;
        setText(String(settled));
        setLastValue(settled);
        onChange(settled);
        onCommit?.(settled);
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter") (e.target as HTMLInputElement).blur();
      }}
    />
  );
}
