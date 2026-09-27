import { PointerSensor, TouchSensor, useSensor } from "@dnd-kit/core";

// iOS 12 has no Pointer Events at all, so on the old iPad a PointerSensor
// never hears a finger and every drag handle is a picture of one. A touch
// sensor is the fallback rather than the rule: a delay before it lifts,
// because on a touchscreen a drag and a scroll start the same way.
const touchOnly = typeof window !== "undefined" && !("PointerEvent" in window);

/** What starts a drag on the reorderable lists. */
export function usePressSensor() {
  const pointer = useSensor(PointerSensor, { activationConstraint: { distance: 4 } });
  const touch = useSensor(TouchSensor, { activationConstraint: { delay: 200, tolerance: 8 } });
  return touchOnly ? touch : pointer;
}
