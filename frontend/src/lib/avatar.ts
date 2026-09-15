/**
 * Standing in for a face.
 *
 * Most people have no photo -- staff and admins are made on the people page
 * and never sit in front of the tablet camera, and a guest may decline or the
 * bar may not ask -- so the fallback is not an afterthought, it is the common
 * case.
 */

/** Enough hues to tell a bar apart, all legible under white text. */
export const HUES = [0, 30, 60, 120, 180, 210, 260, 300, 330];

/**
 * A colour for a name: the same one every time, and usually not their
 * neighbour's.
 *
 * A sum of code points rather than a real hash. The requirement is only that
 * it is stable and spread out, and this is inspectable at a glance.
 */
export function hueFor(name: string): number {
  let total = 0;
  for (const ch of name) total += ch.codePointAt(0) ?? 0;
  return HUES[total % HUES.length];
}

/**
 * The letter to show.
 *
 * Array.from, not [0]: a name beginning with an emoji or any other astral
 * character would otherwise be cut in half down the middle of a surrogate pair
 * and render as a replacement box.
 */
export function initialFor(name: string): string {
  const trimmed = (name ?? "").trim();
  if (!trimmed) return "?";
  return Array.from(trimmed)[0].toUpperCase();
}
