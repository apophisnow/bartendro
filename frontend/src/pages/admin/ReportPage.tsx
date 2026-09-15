import { useState, useEffect, useMemo } from "react";
import { toast } from "sonner";
import { fetchPourReport, type ReportWindow } from "@/api";
import type { PourReport } from "@/types";
import { useUnits } from "@/hooks/useUnits";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

const PERIODS: { label: string; hours: number }[] = [
  { label: "24 hours", hours: 24 },
  { label: "7 days", hours: 24 * 7 },
  { label: "30 days", hours: 24 * 30 },
  { label: "All time", hours: 0 },
];

export default function ReportPage() {
  const units = useUnits();
  const [hours, setHours] = useState(24);
  const [report, setReport] = useState<PourReport | null>(null);
  const [shown, setShown] = useState<number | null>(null);

  // Derived rather than stored: the report on screen is either the period that
  // was asked for or it is not, and a separate flag can disagree with that.
  const loading = shown !== hours;

  useEffect(() => {
    // Guards against a slow wide period landing after a fast narrow one and
    // overwriting it.
    let current = true;
    fetchPourReport({ hours } as ReportWindow)
      .then((r) => {
        if (!current) return;
        setReport(r);
        setShown(hours);
      })
      .catch((err) => {
        if (current) toast.error((err as Error).message);
      });
    return () => {
      current = false;
    };
  }, [hours]);

  const volume = units.largeVolume;

  const busiest = useMemo(
    () => Math.max(1, ...(report?.by_day ?? []).map((d) => d.count)),
    [report]
  );

  return (
    <div className="mx-auto max-w-2xl space-y-6 px-4 py-6">
      <h2 className="text-center text-2xl font-bold">Pours</h2>

      <div className="flex flex-wrap justify-center gap-2">
        {PERIODS.map((p) => (
          <Button
            key={p.hours}
            variant={hours === p.hours ? "secondary" : "outline"}
            onClick={() => setHours(p.hours)}
          >
            {p.label}
          </Button>
        ))}
      </div>

      {loading && !report ? (
        <div className="flex justify-center pt-12">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
        </div>
      ) : !report ? (
        <p className="pt-4 text-center text-muted-foreground">Nothing to report.</p>
      ) : (
        <div className={loading ? "space-y-6 opacity-60" : "space-y-6"}>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat label="Drinks" value={String(report.drinks.count)} />
            <Stat label="Poured" value={volume(report.drinks.volume_ml)} />
            <Stat label="Shots" value={String(report.shots.count)} />
            <Stat label="Shot volume" value={volume(report.shots.volume_ml)} />
          </div>

          {/* Only once somebody has priced a bottle. An unpriced bar would
              otherwise get a confident zero, which is a different claim from
              "nobody has said what anything costs". */}
          {report.cost > 0 && (
            <div className="flex items-baseline justify-between rounded-lg border px-3 py-2">
              <span className="text-sm text-muted-foreground">
                {report.cost_known ? "Cost of what was poured" : "Cost of what could be priced"}
              </span>
              <span className="text-lg font-semibold tabular-nums">{units.money(report.cost)}</span>
            </div>
          )}

          {report.drinks.count === 0 && report.shots.count === 0 && (
            <p className="text-center text-sm text-muted-foreground">
              Nothing was poured in this period.
            </p>
          )}

          {report.by_day.length > 1 && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-base">By day</CardTitle>
              </CardHeader>
              <CardContent className="space-y-1">
                {report.by_day.map((d) => (
                  <div key={d.date} className="flex items-center gap-2 text-sm">
                    <span className="w-24 shrink-0 tabular-nums text-muted-foreground">
                      {d.date}
                    </span>
                    {/* A bar rather than a number: the shape of a week is the
                        thing you are looking for, and a column of digits hides
                        it. */}
                    <span
                      className="h-3 rounded-sm bg-primary/70"
                      style={{ width: `${(d.count / busiest) * 100}%`, minWidth: 4 }}
                    />
                    <span className="shrink-0 tabular-nums">{d.count}</span>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          <Ranked
            title="Top drinks"
            empty="No drinks poured in this period."
            rows={report.top_drinks.map((d) => ({
              // Keyed by name, not id: the report groups by the name a pour
              // was made under, and a deleted recipe has no id left to key on.
              key: d.name,
              name: d.name,
              count: d.count,
              detail: volume(d.volume_ml),
            }))}
          />

          <Ranked
            title="Most used ingredients"
            hint="Counted across every drink that names them, plus any shots."
            empty="Nothing poured yet."
            rows={report.top_ingredients.map((i) => ({
              key: i.ingredient_id,
              name: i.name,
              count: i.count,
              detail: [
                i.volume_ml > 0 ? volume(i.volume_ml) : "",
                i.cost > 0 ? units.money(i.cost) : "",
              ]
                .filter(Boolean)
                .join(" · "),
            }))}
          />
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border px-3 py-2">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold tabular-nums">{value}</div>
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
  rows: { key: string | number; name: string; count: number; detail: string }[];
}) {
  const most = Math.max(1, ...rows.map((r) => r.count));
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
            {rows.slice(0, 15).map((r, i) => (
              <li key={r.key} className="space-y-1">
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <span className="min-w-0 truncate">
                    <span className="mr-2 tabular-nums text-muted-foreground">{i + 1}.</span>
                    {r.name}
                  </span>
                  <span className="shrink-0 tabular-nums">
                    {r.count}
                    {r.detail && <span className="ml-2 text-muted-foreground">{r.detail}</span>}
                  </span>
                </div>
                <div
                  className="h-1.5 rounded-sm bg-primary/60"
                  style={{ width: `${(r.count / most) * 100}%`, minWidth: 4 }}
                />
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}
