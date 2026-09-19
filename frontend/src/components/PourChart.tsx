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

//: The shortest a bar with anything in it may be drawn.
//:
//: In pixels rather than as a percentage of the chart, because visibility is
//: measured in pixels: the same series is drawn at two heights here, and a
//: percentage floor would come out as two different answers. Six is about the
//: smallest mark that still reads as a bar rather than as a thicker baseline.
const MIN_BAR_PX = 6;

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
      {/* items-stretch, not items-end. With the columns sized to their own
          content a percentage height has nothing to resolve against and
          collapses to nothing -- so every bar with a drink in it was
          invisible and only the fixed-pixel empty ones drew, which is exactly
          backwards. The bar is pushed to the bottom by justify-end instead. */}
      <div
        className={`flex items-stretch gap-0.5 border-b sm:gap-1 ${big ? "h-56 sm:h-72" : "h-28"}`}
        role="img"
        aria-label={`Pours by ${bucket}, ${series.length} columns, busiest ${most}`}
      >
        {series.map((b) => (
          <div
            key={b.at}
            className="group flex min-w-0 flex-1 flex-col justify-end"
            // The only text an empty column carries, so a gap can still be
            // asked about rather than only looked at.
            title={`${bucketLabel(b.at, bucket)} — ${b.count}`}
          >
            {/* Nothing at all for an empty slice: the baseline under the
                whole row already says where the floor is, and a stub there
                reads as a very quiet hour rather than as no hour. The column
                itself stays full height, so it can still be hovered for the
                count. */}
            {b.count > 0 && (
              <div
                /* The theme's first chart shade rather than a hardcoded
                   emerald, which is what this was and which no longer had
                   anything to do with the rest of the machine once the bar
                   could choose a colour. `chart-2` on hover is the next step
                   up the same ramp, so hovering lightens rather than changing
                   the subject. */
                className="w-full rounded-t-sm bg-chart-1 transition-all group-hover:bg-chart-2"
                style={{ height: `${height(b.count, most)}%`, minHeight: MIN_BAR_PX }}
              />
            )}
          </div>
        ))}
      </div>
      <div className={`flex gap-0.5 pt-1.5 sm:gap-1 ${big ? "text-sm" : "text-[10px]"}`}>
        {series.map((b, i) => (
          <span key={b.at} className="min-w-0 flex-1 truncate text-center text-muted-foreground">
            {captions.has(i) ? bucketLabel(b.at, bucket) : " "}
          </span>
        ))}
      </div>
    </div>
  );
}
