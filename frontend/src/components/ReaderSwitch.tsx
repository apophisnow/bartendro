import { useState } from "react";
import { SwitchRow } from "@/components/OptionRows";
import { listensToReader, setListensToReader } from "@/lib/scans";

/**
 * Whether the page answers the reader on the machine, or only staff scanners.
 *
 * On by default, because a bar whose only reader is the one on the machine
 * enters its glasses with it. Off is for the bar that has a scanner phone and
 * guests at the counter: every one of them tapping in would otherwise land
 * here as well.
 */
export default function ReaderSwitch() {
  const [on, setOn] = useState(listensToReader);
  return (
    <SwitchRow
      label="Listen to the machine's reader"
      hint="Off while guests are tapping in at the bar, so their taps do not land here."
      checked={on}
      onChange={(v) => {
        setListensToReader(v);
        setOn(v);
      }}
    />
  );
}
