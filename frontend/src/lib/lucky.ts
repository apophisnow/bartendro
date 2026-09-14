/**
 * Choosing a drink for someone who did not want to choose.
 *
 * Pulled out of the button because picking at random has more edges than it
 * looks: pressing it must always leave a drink on screen, and must not hand
 * back the one already showing, or it reads as having done nothing at all --
 * or worse, as having broken.
 */
export function pickLucky<T extends { id: number }>(
  available: T[],
  current: T | null,
  random: () => number = Math.random
): T | null {
  if (available.length === 0) return null;

  // Anything but what is already on screen, unless that is all there is.
  const others = available.filter((d) => d.id !== current?.id);
  const pool = others.length > 0 ? others : available;

  return pool[Math.floor(random() * pool.length)] ?? pool[0];
}
