import type { Bucket } from "@/types";

/**
 * Turning a list of buckets into something a person can read across a room.
 *
 * Kept away from the components because the awkward parts are all arithmetic
 * and none of them are obvious: which columns get a label when there are
 * ninety of them, what the tallest bar should be scaled against, and what to
 * do with a chart that is one column wide.
 */

//: The shortest the top of the chart may be.
//:
//: Scaling to the busiest column alone means one drink fills the whole frame,
//: which reads as a heaving bar rather than as one drink. Holding the ceiling
//: at four keeps a quiet evening looking quiet, and stops the chart changing
//: shape dramatically between the first drink and the second.
export const MIN_CEILING = 4;

/** What the top of the chart represents. Never 0 -- everything divides by it. */
export function peak(series: Bucket[]): number {
  return Math.max(MIN_CEILING, ...series.map((b) => b.count));
}

/**
 * How tall to draw a column, as a percentage of the chart.
 *
 * Proportion only. A bucket with one drink in a busy night is a fraction of a
 * percent, and making sure that still draws as something is a job for a floor
 * measured in pixels rather than one measured in percent -- the same chart is
 * rendered at two heights, and a percentage floor means two different results.
 * See PourChart, which sets it.
 */
export function height(count: number, most: number): number {
  if (count <= 0) return 0;
  return Math.round((count / most) * 100);
}

/** A column's moment, as a clock or a date. */
export function bucketLabel(at: number, bucket: "hour" | "day"): string {
  const when = new Date(at * 1000);
  if (bucket === "hour") {
    return when.toLocaleTimeString(undefined, { hour: "numeric" });
  }
  return when.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

/**
 * Which columns to write a label under.
 *
 * A wall display with ninety columns cannot label them all, and labelling
 * every nth from the left leaves the most recent one -- the one anybody
 * actually looks at -- unlabelled about nine times in ten. So they are
 * counted back from the end, and the first is always kept because a chart
 * with no label at its left edge does not say when it starts.
 */
export function labelled(series: Bucket[], room: number): Set<number> {
  const keep = new Set<number>();
  if (series.length === 0) return keep;
  const every = Math.max(1, Math.ceil(series.length / Math.max(1, room)));
  for (let i = series.length - 1; i >= 0; i -= every) keep.add(i);
  keep.add(0);
  return keep;
}

/**
 * The busiest slice, for a board that wants to boast about it.
 *
 * Null when nothing was poured at all, so a quiet night says nothing rather
 * than naming an arbitrary empty hour as its best.
 */
export function busiest(series: Bucket[]): Bucket | null {
  let best: Bucket | null = null;
  for (const b of series) {
    if (b.count > 0 && (best === null || b.count > best.count)) best = b;
  }
  return best;
}

/**
 * How long ago something happened, in the words a room uses.
 *
 * Not a clock time. Nobody reading a wall across a party is doing arithmetic
 * on "21:47" -- the feed is about recency, and "just now" is the whole of what
 * the newest line has to say.
 *
 * `now` is passed in rather than read here so the same second can be handed to
 * every row of a list, and so this can be tested without a clock.
 */
export function timeAgo(at: number, now: number): string {
  const seconds = Math.max(0, Math.round(now - at));
  // Generous, because a pour takes a few seconds and the board polls on top of
  // that. Something that finished forty seconds ago is still "just now" to
  // somebody who watched it happen.
  if (seconds < 45) return "just now";

  const minutes = Math.round(seconds / 60);
  if (minutes <= 1) return "a minute ago";
  if (minutes < 60) return `${minutes} minutes ago`;

  const hours = Math.round(minutes / 60);
  if (hours <= 1) return "an hour ago";
  if (hours < 24) return `${hours} hours ago`;

  const days = Math.round(hours / 24);
  return days <= 1 ? "yesterday" : `${days} days ago`;
}

/**
 * "a" or "an", for reading a drink's name aloud.
 *
 * Crude on purpose -- the first letter, and nothing else. It is right for
 * every drink on a bar menu and wrong for the handful of English words this
 * will never see ("an hour", "a university"), and the alternative is a
 * pronunciation dictionary shipped to a wall display.
 */
export function article(name: string): string {
  return /^[aeiou]/i.test(name.trim()) ? "an" : "a";
}

/** How long a period is, in words, for a heading. */
export function describePeriod(hours: number): string {
  if (hours === 0) return "all time";
  if (hours < 24) return `${hours} hours`;
  const days = Math.round(hours / 24);
  if (days === 1) return "24 hours";
  if (days === 7) return "7 days";
  if (days === 30) return "30 days";
  return `${days} days`;
}
