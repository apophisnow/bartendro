import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { fetchPublicDashboard } from "@/api";
import { useUnits } from "@/hooks/useUnits";
import { article, busiest, bucketLabel, timeAgo } from "@/lib/dashboard";
import PourChart from "@/components/PourChart";
import type { PublicDashboard, RecentPour } from "@/types";
import Waiting from "@/components/Waiting";
import Avatar from "@/components/Avatar";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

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
 * Names do appear, in the feed and only there, and only while the bar says so
 * -- `wall_shows_names` turns the lot off, and a guest can take their own name
 * off on their account page. A bar announcing "Bob poured a Tequila Sunrise"
 * on a screen is doing what a bartender does out loud, to the same room; both
 * switches exist because that is not always wanted.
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

  // The timer above is the slow certainty; this is what makes a drink appear
  // on the wall as it is poured rather than up to a minute afterwards.
  useLiveRefresh(load);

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
    /* Two rows rather than one, and every region placed by hand.
     *
     * Auto-flow would put the feed beside the headline number, which is where
     * it was: the column started at the top of the page and the cards started
     * below a run of large type, so nothing lined up with anything. The number
     * keeps its own row over the left column; the cards and the feed share the
     * one below, which is what makes their tops meet. */
    <div className="mx-auto grid max-w-7xl gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[minmax(0,1fr)_22rem] lg:grid-rows-[auto_auto]">
      {/* The one number the room came for. Everything else is supporting. */}
      <div className="text-center lg:col-start-1 lg:row-start-1">
        <p className="text-7xl font-bold tabular-nums leading-none sm:text-8xl">
          {board.poured.count}
        </p>
        <p className="pt-2 text-lg text-muted-foreground sm:text-2xl">
          {board.poured.count === 1 ? "drink poured" : "drinks poured"}
        </p>
      </div>

      <div className="space-y-6 lg:col-start-1 lg:row-start-2">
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

        {/* Small, and only when it is actually stale. The room does not need
            to know the machine is fine; it does need to know when it is not. */}
        {failed && (
          <p className="text-center text-xs text-muted-foreground">
            Not answering just now — these figures are the last it sent.
          </p>
        )}
      </div>

      {/* The feed, in a column of its own. No heading: every line already says
          what it is, and "Just poured" over a list of sentences each beginning
          with a name is a label for something that was not unclear.

          Newest at the top, oldest at the bottom, the way the server sends
          them -- and an arrival opens a space at the top and pushes the rest
          down rather than appearing among them. See `make-room` and `arrive`:
          the push is what makes it read as new, and it was the half that was
          missing while the card flew up from the floor instead.

          Taken out of the flow, which is the only way the clipping works. A
          grid row is as tall as its tallest item, so a feed that was laying
          itself out normally *was* the height -- ten drinks made the row ten
          drinks tall, the cards beside it stopped well short, and
          `overflow-hidden` had nothing to clip against. Absolute, it measures
          nothing, the row is the height of the cards, and the drinks that do
          not fit leave by the floor. */}
      <aside className="relative min-h-0 overflow-hidden lg:col-start-2 lg:row-start-2">
        {board.recent.length === 0 ? (
          <p className="rounded-xl border bg-card p-4 text-center text-muted-foreground sm:text-xl">
            Nothing yet. Be the first.
          </p>
        ) : (
          <ol className="flex flex-col lg:absolute lg:inset-x-0 lg:top-0">
            {board.recent.map((pour) => (
              // Keyed on the pour rather than the index, so only the drink
              // that actually arrived is a new element -- which is what makes
              // one card rise while the rest stay put, instead of all ten
              // animating every time the board refreshes.
              <Order key={`${pour.at}-${pour.name}-${pour.drink}`} pour={pour} now={now} />
            ))}
          </ol>
        )}
      </aside>
    </div>
  );
}

/**
 * One drink, as somebody would say it.
 *
 * "Bob poured a Tequila Sunrise, just now."
 *
 * A pour with nobody against it is not that sentence with a word swapped into
 * it. "Somebody poured a Negroni" beside a blank circle is two placeholders
 * holding a space open for a person who is not coming -- and on a board where
 * a guest can take their own name off, that space is exactly what they asked
 * not to have. So the line is simply what happened: "Poured a Negroni". No
 * face, no stand-in for a name, and a drink still on the wall.
 *
 * A card of its own rather than a row in a list, which is what a feed is made
 * of: each one is a whole statement and reads on its own, so there is nothing
 * for a heading or a set of column rules to do.
 *
 * The face first, because across a room a photograph is recognised well before
 * a word is read -- which is the entire reason to put one on a wall. Most
 * people have none, and `Avatar` has always known what to do about that.
 *
 * It rises in rather than appearing, which is the whole of the "live" in live
 * feed: from across a room movement is what says the board is awake, and a
 * static list of the same ten drinks does not.
 */
function Order({ pour, now }: { pour: RecentPour; now: number }) {
  // Blank for a pour nobody swiped a glass for, and blank for somebody who has
  // taken their name off the board. The two look the same on the wall on
  // purpose: the second is only private if it is indistinguishable from the
  // first.
  const who = pour.name;
  return (
    // A grid of one row, so `make-room` has a row to open. The inner box is
    // what gets clipped while it does, and it carries the spacing between
    // cards -- put on the list as a `gap` instead, the space would be there at
    // full height before the drink that belongs in it.
    <li className="arriving grid grid-rows-[1fr]">
      <div className="min-h-0 overflow-hidden pb-3">
        <div className="flex items-start gap-3 rounded-xl border bg-card p-3">
          {who && <Avatar name={who} photo={pour.photo} size={44} />}
          <div className="min-w-0 flex-1">
            <p className="text-lg leading-snug">
              {who ? (
                <>
                  <span className="font-semibold">{who}</span> poured {article(pour.drink)}{" "}
                  {pour.drink}
                </>
              ) : (
                <>
                  Poured {article(pour.drink)} {pour.drink}
                </>
              )}
            </p>
            <p className="pt-0.5 text-sm text-muted-foreground">{timeAgo(pour.at, now)}</p>
          </div>
        </div>
      </div>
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
