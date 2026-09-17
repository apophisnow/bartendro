import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { fetchPublicDashboard } from "@/api";
import { useUnits } from "@/hooks/useUnits";
import { article, busiest, bucketLabel, timeAgo } from "@/lib/dashboard";
import PourChart from "@/components/PourChart";
import type { PublicDashboard, RecentPour } from "@/types";
import Waiting from "@/components/Waiting";

/**
 * The board on the wall.
 *
 * Read from across a room by people holding drinks, so it is large, it has no
 * controls, and it refreshes itself. There is nothing to click because
 * whoever is looking at it is not standing at the machine.
 *
 * What it shows is decided by the server -- /ws/dashboard is public, and what
 * it sends is an allowlist rather than the report with keys deleted. See
 * ws/report.py for why the rule lives there rather than here: a screen is the
 * wrong place to be the last defence against putting somebody's drinking on a
 * wall. No ingredient volumes, no money, and no tally per person.
 *
 * Names do appear, in the feed and only there. A bar announcing "Bob ordered a
 * Tequila Sunrise" on a screen is doing what a bartender does out loud, to the
 * same room.
 *
 * `?hours=` sets the window, so an operator can point a browser at
 * /dashboard?hours=6 for one evening and leave it. Twenty-four rolling hours
 * by default, because a party that runs past midnight is still one party.
 */

// Twice as often as it was. The totals were happy at twenty seconds; a feed
// that calls a drink "just now" a full twenty seconds after it was not is a
// feed somebody standing next to the machine can catch out.
const REFRESH_MS = 10000;

//: How often the wording of the feed is redone without asking the machine
//: anything. "just now" has to become "a minute ago" on its own, or a quiet
//: half hour leaves the board insisting the last drink was poured this second.
const TICK_MS = 15000;

export default function DashboardPage() {
  const [params] = useSearchParams();
  const hours = Number(params.get("hours") ?? 24);
  const [board, setBoard] = useState<PublicDashboard | null>(null);
  const [failed, setFailed] = useState(false);
  //: One second handed to every row, so a list cannot disagree with itself
  //: about what "now" is halfway down.
  const [now, setNow] = useState(() => Date.now() / 1000);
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

  useEffect(() => {
    const tick = setInterval(() => setNow(Date.now() / 1000), TICK_MS);
    return () => clearInterval(tick);
  }, []);

  if (!board) {
    return <Waiting full />;
  }

  const best = busiest(board.series);
  // One drink, not ten. A leaderboard of everything the bar has poured is a
  // thing to study, and nobody studies a wall -- they glance at it. What a
  // glance can carry is which drink the party has decided on.
  const favourite = board.top_drinks[0] ?? null;
  // A tie is worth saying rather than resolving silently: with two drinks on
  // the same count the list order is alphabetical, which is not a fact about
  // the party.
  const tied = board.top_drinks.filter((d) => d.count === favourite?.count).length > 1;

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

      {/* What the party has decided on, in one line. This was a leaderboard
          of ten with a bar chart beside it -- a thing to study, and nobody
          studies a wall. */}
      {favourite && (
        <div className="rounded-xl border bg-card px-4 py-5 text-center sm:py-6">
          <p className="text-xs uppercase tracking-wide text-muted-foreground sm:text-sm">
            {tied ? "Joint favourite" : "Most popular"}
          </p>
          <p className="pt-1 text-3xl font-bold leading-tight sm:text-5xl">{favourite.name}</p>
          <p className="pt-1 text-sm text-muted-foreground sm:text-lg">
            {favourite.count === 1 ? "poured once" : `poured ${favourite.count} times`}
          </p>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Figure label="On the menu" value={String(board.drinks.count)} />
        <Figure label="Shots" value={String(board.shots.count)} />
        <Figure label="Poured" value={units.largeVolume(board.poured.volume_ml)} />
        <Figure label="Drinking" value={board.people === 0 ? "--" : String(board.people)} />
      </div>

      <section className="rounded-xl border bg-card p-4 sm:p-6">
        <h2 className="pb-3 text-xl font-semibold sm:text-2xl">Just poured</h2>
        {board.recent.length === 0 ? (
          <p className="py-4 text-center text-muted-foreground sm:text-xl">
            Nothing yet. Be the first.
          </p>
        ) : (
          <ol className="space-y-2">
            {board.recent.map((pour) => (
              // Keyed on the pour rather than the index, so an arrival at the
              // top shifts the rows that are already there instead of
              // re-labelling every one of them -- which is what makes the
              // animation read as a new line pushing in.
              <Order key={`${pour.at}-${pour.name}-${pour.drink}`} pour={pour} now={now} />
            ))}
          </ol>
        )}
      </section>

      <section className="rounded-xl border bg-card p-4 sm:p-6">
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

/**
 * One line of the feed, as somebody would say it.
 *
 * "Bob ordered a Tequila Sunrise, just now." A pour nobody claimed a glass for
 * is "somebody", because that is what happened -- the alternative is either a
 * gap in the list or a name invented for a stranger.
 *
 * The newest line slides in rather than appearing, which is the whole of the
 * "live" in live feed: from across a room, movement is what says the board is
 * awake and a static list of the same ten drinks does not.
 */
function Order({ pour, now }: { pour: RecentPour; now: number }) {
  return (
    <li className="flex animate-in items-baseline justify-between gap-4 border-b py-2 duration-300 last:border-0 slide-in-from-top-4 fade-in-0">
      <span className="min-w-0 text-lg sm:text-2xl">
        <span className="font-semibold">{pour.name || "Somebody"}</span> ordered{" "}
        {article(pour.drink)} {pour.drink}
      </span>
      <span className="shrink-0 text-sm text-muted-foreground sm:text-lg">
        {timeAgo(pour.at, now)}
      </span>
    </li>
  );
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border bg-card px-4 py-3 text-center">
      <div className="text-2xl font-semibold tabular-nums sm:text-4xl">{value}</div>
      <div className="pt-0.5 text-xs text-muted-foreground sm:text-sm">{label}</div>
    </div>
  );
}
