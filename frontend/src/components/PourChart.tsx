import type { Bucket } from "@/types";
import { bucketLabel, height, labelled, peak } from "@/lib/dashboard";

/**
 * What the machine did, over time.
 *
 * Bars rather than a line, because the question is "how busy was nine
 * o'clock" and not "what is the trend" -- and because the empty buckets the
 * server takes care to send are only legible as gaps if the full ones are
 * solid.
 *
 * No charting library. This is a row of divs with heights, which is the whole
 * of what a bar chart is, and it costs nothing on a machine serving a tablet
 * over its own access point.
 */
export default function PourChart({
  series,
  bucket,
  big = false,
  labels = 8,
}: {
  series: Bucket[];
  bucket: "hour" | "day";
  /** For a screen being read across a room rather than held. */
  big?: boolean;
  /** Roughly how many columns to write a caption under. */
  labels?: number;
}) {
  if (series.length === 0) {
    return (
      <p className={`py-6 text-center text-muted-foreground ${big ? "text-xl" : "text-sm"}`}>
        Nothing poured yet.
      </p>
    );
  }

  const most = peak(series);
  const captions = labelled(series, labels);

  return (
    <div>
      <div
        className={`flex items-end gap-px ${big ? "h-56 sm:h-72" : "h-28"}`}
        role="img"
        aria-label={`Pours by ${bucket}, ${series.length} columns, busiest ${most}`}
      >
        {series.map((b) => (
          <div
            key={b.at}
            className="group relative flex min-w-0 flex-1 flex-col justify-end"
            // The only text an empty column carries, so a gap can still be
            // asked about rather than only looked at.
            title={`${bucketLabel(b.at, bucket)} — ${b.count}`}
          >
            <div
              className={
                "w-full rounded-t-sm transition-[height] " +
                (b.count > 0 ? "bg-primary" : "bg-muted-foreground/15")
              }
              style={{ height: b.count > 0 ? `${height(b.count, most)}%` : "2px" }}
            />
          </div>
        ))}
      </div>
      <div className={`flex gap-px pt-1 ${big ? "text-sm" : "text-[10px]"}`}>
        {series.map((b, i) => (
          <span key={b.at} className="min-w-0 flex-1 truncate text-center text-muted-foreground">
            {captions.has(i) ? bucketLabel(b.at, bucket) : " "}
          </span>
        ))}
      </div>
    </div>
  );
}
