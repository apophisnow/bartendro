import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { fetchBarBac, fetchPourReport, type ReportWindow } from "@/api";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useUnits } from "@/hooks/useUnits";
import { band } from "@/lib/bac";
import { busiest, bucketLabel, describePeriod } from "@/lib/dashboard";
import { formatBac } from "@/lib/units";
import PourChart from "@/components/PourChart";
import Avatar from "@/components/Avatar";
import type { PourReport, UserBac } from "@/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ExternalLink, RefreshCw } from "lucide-react";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

/**
 * The bar, from behind it.
 *
 * Everything the board on the wall deliberately leaves out: what it cost, how
 * much of each bottle has gone, who is drinking it and roughly how drunk they
 * are. Which is why this is the one page that reads from both the report and
 * the blood-alcohol endpoint, and why it is administrators only.
 *
 * Not a second report page. That one answers "what happened over this period"
 * in detail and is the place to go digging. This answers "how is tonight
 * going" at a glance, which during a party is the only question anybody
 * actually has time for.
 */

const PERIODS = [
  { label: "Tonight", hours: 12 },
  { label: "24 hours", hours: 24 },
  { label: "7 days", hours: 24 * 7 },
  { label: "All time", hours: 0 },
];

const REFRESH_MS = 30000;

export default function DashboardPage() {
  const [hours, setHours] = useState(12);
  const [report, setReport] = useState<PourReport | null>(null);
  const [drunk, setDrunk] = useState<UserBac[]>([]);
  const [busy, setBusy] = useState(false);
  const units = useUnits();
  const { options: display } = useDisplayOptions();

  const load = useCallback(() => {
    return Promise.all([
      fetchPourReport({ hours } as ReportWindow).then(setReport),
      // The estimate is its own endpoint and its own window -- it is always
      // "right now", because that is the only moment the number means
      // anything. A failure here must not take the takings with it.
      display.show_bac
        ? fetchBarBac()
            .then(setDrunk)
            .catch(() => undefined)
        : Promise.resolve(),
    ])
      .catch((err) => toast.error((err as Error).message))
      .finally(() => setBusy(false));
  }, [hours, display.show_bac]);

  useEffect(() => {
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  useLiveRefresh(load);

  const refresh = () => {
    setBusy(true);
    load();
  };

  if (!report) {
    return <Waiting />;
  }

  const best = busiest(report.series);
  const poured = report.drinks.count + report.shots.count;
  const mostOrdered = Math.max(1, ...report.top_drinks.map((d) => d.count));
  const mostUsed = Math.max(1, ...report.top_ingredients.map((i) => i.volume_ml));
  const drinkers = Math.max(1, ...report.top_users.map((u) => u.count));

  return (
    <PageShell
      title="Dashboard"
      width="wide"
      actions={
        <div className="flex items-center gap-1">
          {/* The same history, minus everything a guest must not see. Here
            because this is where somebody decides to put it on the TV. */}
          <Button variant="ghost" size="sm" render={<Link to="/dashboard" />}>
            <ExternalLink className="mr-1.5 h-4 w-4" />
            Wall
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Refresh"
            disabled={busy}
            onClick={refresh}
          >
            <RefreshCw className={`h-4 w-4 ${busy ? "animate-spin" : ""}`} />
          </Button>
        </div>
      }
    >
      <div className="flex flex-wrap gap-2">
        {PERIODS.map((p) => (
          <Button
            key={p.hours}
            size="sm"
            variant={hours === p.hours ? "secondary" : "outline"}
            onClick={() => setHours(p.hours)}
          >
            {p.label}
          </Button>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Figure label="Poured" value={String(poured)} sub={`${report.drinks.count} on the menu`} />
        <Figure
          label="Volume"
          value={units.largeVolume(report.drinks.volume_ml + report.shots.volume_ml)}
        />
        <Figure
          label={report.cost_known ? "Cost" : "Cost so far"}
          value={report.cost > 0 ? units.money(report.cost) : "--"}
          sub={report.cost > 0 && !report.cost_known ? "some bottles unpriced" : undefined}
        />
        <Figure label="Drinkers" value={report.people === 0 ? "--" : String(report.people)} />
      </div>

      <Card>
        <CardHeader className="flex-row items-baseline justify-between gap-3 pb-2">
          <CardTitle className="text-base">
            By the {report.bucket === "hour" ? "hour" : "day"}
          </CardTitle>
          <span className="text-xs text-muted-foreground">
            {best
              ? `busiest ${bucketLabel(best.at, report.bucket)} — ${best.count}`
              : describePeriod(hours)}
          </span>
        </CardHeader>
        <CardContent>
          <PourChart series={report.series} bucket={report.bucket} />
        </CardContent>
      </Card>

      {drunk.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">How the room is doing</CardTitle>
            <p className="text-xs text-muted-foreground">
              Guesses from what this machine poured, not from what anybody drank. No basis for
              telling anybody they can drive.
            </p>
          </CardHeader>
          <CardContent className="space-y-2">
            {drunk.map((person) => (
              <div key={person.user_id} className="flex items-center gap-3">
                <Avatar name={person.name} photo={person.photo} size={28} />
                <span className="min-w-0 flex-1 truncate text-sm">{person.name}</span>
                <span className="shrink-0 text-xs text-muted-foreground">
                  {person.drinks.toFixed(1)} drinks
                  {person.assumed_weight && ", assumed build"}
                </span>
                <span
                  className={`shrink-0 text-sm font-semibold tabular-nums ${band(person.bac).tone}`}
                >
                  ~{formatBac(person.bac)}
                </span>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      <Ranked
        title="Top drinks"
        empty="Nothing poured in this period."
        rows={report.top_drinks.map((d) => ({
          key: d.name,
          name: d.name,
          value: String(d.count),
          share: d.count / mostOrdered,
        }))}
      />

      <Ranked
        title="Who is drinking"
        hint="Pours with nobody swiped are left out, which is why this can add up to less than the total."
        empty="Nobody has swiped a glass."
        rows={report.top_users.map((u) => ({
          key: u.user_id,
          name: u.name,
          photo: u.photo,
          value: [
            `${u.count}`,
            units.largeVolume(u.volume_ml),
            u.cost_known && u.cost > 0 ? units.money(u.cost) : "",
          ]
            .filter(Boolean)
            .join(" · "),
          share: u.count / drinkers,
        }))}
      />

      {/* "Out of the bottles" read as how much was left in them, which is a
          fair reading of those words and the opposite of what this is: it is
          summed over the pour log and knows nothing about how full anything
          is, which is why it can answer at all for a pump with no measured
          bottle on it. An ounce beside one of those looked like the last of
          the bourbon. */}
      <Ranked
        title="What we poured"
        empty="Nothing poured yet."
        rows={report.top_ingredients.map((i) => ({
          key: i.ingredient_id,
          name: i.name,
          // A tenth of an ounce, because these are single bottles over an
          // evening rather than the night's total: a 44 ml pour is 1.49, and
          // whole ounces turned it into a 1 that tallies with nothing.
          value: [units.largeVolume(i.volume_ml, 1), i.cost > 0 ? units.money(i.cost) : ""]
            .filter(Boolean)
            .join(" · "),
          share: i.volume_ml / mostUsed,
        }))}
      />
    </PageShell>
  );
}

function Figure({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="bg-card rounded-md border px-3 py-2">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold tabular-nums">{value}</div>
      {sub && <div className="pt-0.5 text-[10px] text-muted-foreground">{sub}</div>}
    </div>
  );
}

function Ranked({
  title,
  hint,
  empty,
  rows,
}: {
  title: string;
  hint?: string;
  empty: string;
  rows: { key: string | number; name: string; photo?: string; value: string; share: number }[];
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-base">{title}</CardTitle>
        {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <p className="py-2 text-sm text-muted-foreground">{empty}</p>
        ) : (
          <ol className="space-y-2">
            {rows.slice(0, 12).map((r, i) => (
              <li key={r.key} className="space-y-1">
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <span className="flex min-w-0 items-center gap-2">
                    <span className="tabular-nums text-muted-foreground">{i + 1}.</span>
                    {r.photo !== undefined && <Avatar name={r.name} photo={r.photo} size={20} />}
                    <span className="min-w-0 truncate">{r.name}</span>
                  </span>
                  <span className="shrink-0 tabular-nums text-muted-foreground">{r.value}</span>
                </div>
                <div
                  className="h-1.5 rounded-sm bg-primary/60"
                  style={{ width: `${Math.max(2, r.share * 100)}%` }}
                />
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}
