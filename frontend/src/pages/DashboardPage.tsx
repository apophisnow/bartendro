import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { fetchPublicDashboard } from "@/api";
import { useUnits } from "@/hooks/useUnits";
import { busiest, bucketLabel } from "@/lib/dashboard";
import PourChart from "@/components/PourChart";
import type { PublicDashboard } from "@/types";

/**
 * The board on the wall.
 *
 * Read from across a room by people holding drinks, so it is large, it has no
 * controls, and it refreshes itself. There is nothing to click because
 * whoever is looking at it is not standing at the machine.
 *
 * What it shows is decided by the server -- /ws/dashboard is public and sends
 * counts, a shape over time and a leaderboard of drinks, and nothing else. No
 * names, no ingredient volumes, no money. See ws/report.py for why the rule
 * lives there rather than here: a screen is the wrong place to be the last
 * defence against putting somebody's drinking on a wall.
 *
 * `?hours=` sets the window, so an operator can point a browser at
 * /dashboard?hours=6 for one evening and leave it. Twenty-four rolling hours
 * by default, because a party that runs past midnight is still one party.
 */

const REFRESH_MS = 20000;

export default function DashboardPage() {
  const [params] = useSearchParams();
  const hours = Number(params.get("hours") ?? 24);
  const [board, setBoard] = useState<PublicDashboard | null>(null);
  const [failed, setFailed] = useState(false);
  const units = useUnits();

  const load = useCallback(
    () =>
      fetchPublicDashboard({ hours: Number.isFinite(hours) ? hours : 24 })
        .then((next) => {
          setBoard(next);
          setFailed(false);
        })
        // Keep whatever is on screen. A wall display that blanks because one
        // request timed out is worse than one showing figures a minute old,
        // and nobody is standing there to retry it.
        .catch(() => setFailed(true)),
    [hours]
  );

  useEffect(() => {
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  if (!board) {
    return (
      <div className="flex min-h-[70vh] items-center justify-center">
        <div className="h-10 w-10 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  const best = busiest(board.series);
  // The leaderboard is scaled against the most-ordered drink, not against the
  // busiest hour: they are different numbers and using one for the other made
  // every bar the wrong length.
  const mostOrdered = Math.max(1, ...board.top_drinks.map((d) => d.count));

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6">
      {/* The one number the room came for. Everything else is supporting. */}
      <div className="text-center">
        <p className="text-7xl font-bold tabular-nums leading-none sm:text-8xl">
          {board.poured.count}
        </p>
        <p className="pt-2 text-lg text-muted-foreground sm:text-2xl">
          {board.poured.count === 1 ? "drink poured" : "drinks poured"}
        </p>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Figure label="On the menu" value={String(board.drinks.count)} />
        <Figure label="Shots" value={String(board.shots.count)} />
        <Figure label="Poured" value={units.largeVolume(board.poured.volume_ml)} />
        <Figure label="Drinking" value={board.people === 0 ? "--" : String(board.people)} />
      </div>

      <section className="rounded-xl border bg-card/80 p-4 sm:p-6">
        <header className="flex items-baseline justify-between gap-4 pb-3">
          <h2 className="text-xl font-semibold sm:text-2xl">
            By the {board.bucket === "hour" ? "hour" : "day"}
          </h2>
          {best && (
            <p className="text-sm text-muted-foreground sm:text-base">
              busiest {bucketLabel(best.at, board.bucket)} — {best.count}
            </p>
          )}
        </header>
        <PourChart series={board.series} bucket={board.bucket} big labels={10} />
      </section>

      <section className="rounded-xl border bg-card/80 p-4 sm:p-6">
        <h2 className="pb-3 text-xl font-semibold sm:text-2xl">Going well</h2>
        {board.top_drinks.length === 0 ? (
          <p className="py-4 text-center text-muted-foreground sm:text-xl">
            Nothing yet. Be the first.
          </p>
        ) : (
          <ol className="space-y-3">
            {board.top_drinks.map((drink, i) => (
              <li key={drink.name} className="space-y-1.5">
                <div className="flex items-baseline justify-between gap-4">
                  <span className="min-w-0 truncate text-lg sm:text-2xl">
                    <span className="mr-3 tabular-nums text-muted-foreground">{i + 1}</span>
                    {drink.name}
                  </span>
                  <span className="shrink-0 text-lg font-semibold tabular-nums sm:text-2xl">
                    {drink.count}
                  </span>
                </div>
                <div
                  className="h-2 rounded-sm bg-primary/70"
                  style={{ width: `${Math.max(3, (drink.count / mostOrdered) * 100)}%` }}
                />
              </li>
            ))}
          </ol>
        )}
      </section>

      {/* Small, and only when it is actually stale. The room does not need to
          know the machine is fine; it does need to know when it is not. */}
      {failed && (
        <p className="text-center text-xs text-muted-foreground">
          Not answering just now — these figures are the last it sent.
        </p>
      )}
    </div>
  );
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border bg-card/80 px-4 py-3 text-center">
      <div className="text-2xl font-semibold tabular-nums sm:text-4xl">{value}</div>
      <div className="pt-0.5 text-xs text-muted-foreground sm:text-sm">{label}</div>
    </div>
  );
}
