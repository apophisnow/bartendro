import { useMemo, useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { useInventory } from "@/hooks/useInventory";
import PageShell from "@/components/PageShell";
import { Button } from "@/components/ui/button";
import { useUnits } from "@/hooks/useUnits";
import { setPantry } from "@/api";
import { inventory, objectives, type Goal, type Plan } from "@/lib/advisor";
import type { AdvisorData, AdvisorRecipe } from "@/types";

const tabs = [
  "Overview",
  "Recommendations",
  "Simulator",
  "Event planner",
  "Shopping list",
  "Pantry",
] as const;
type Tab = (typeof tabs)[number];
type Bar = ReturnType<typeof inventory>;
const panel = "rounded-xl border bg-card p-4 space-y-3";
const field = "rounded-md border bg-background px-3 py-2 min-w-0 max-w-full";
const muted = "text-sm text-muted-foreground";
const toggle = (ids: number[], id: number) =>
  ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id];
const signed = (n: number) => (n > 0 ? "+" + n : n);

function Drinks({
  title,
  list,
  bar,
  layout,
}: {
  title: string;
  list: AdvisorRecipe[];
  bar: Bar;
  layout: number[];
}) {
  if (!list.length) return null;
  return (
    <details>
      <summary className="cursor-pointer py-1 font-medium">
        {title} · {list.length}
      </summary>
      <div className="grid gap-3 py-3 sm:grid-cols-2 lg:grid-cols-3">
        {list.map((r) => {
          const notes = Object.keys(r.needs).map((k) => {
            const route = bar
              .routesFor(r, +k)
              .find((ids) => ids.every((id) => layout.includes(id)));
            return (
              bar.name(+k) +
              (r.choices?.[k]?.preferred ? " · prefers " + bar.name(r.choices[k].preferred!) : "") +
              (route
                ? route.length > 1
                  ? " (blend of " + route.map(bar.name).join(" + ") + ")"
                  : route[0] === +k
                    ? " (exact)"
                    : r.choices?.[k]?.guest_alternatives?.includes(route[0])
                      ? " (ask guest about " + bar.name(route[0]) + ")"
                      : " (approved " + bar.name(route[0]) + ")"
                : " (missing)")
            );
          });
          const left = bar.baseline.includes(r) ? bar.servings(r) : null;
          return (
            <div key={r.id} className="flex gap-3">
              <img
                loading="lazy"
                className="size-12 rounded-lg object-cover"
                alt=""
                src={r.photo || "/images/drinks/default.svg"}
              />
              <div>
                <strong>
                  {r.featured ? "★ " : ""}
                  {r.name}
                </strong>
                <p className={muted}>{notes.join(", ")}</p>
                {!!Object.keys(r.manual).length && (
                  <p className={muted}>By hand · {Object.keys(r.manual).join(", ")}</p>
                )}
                {layout === bar.current && left !== null && <p>{left} pours left</p>}
                {!!(r.requests + r.pours) && (
                  <p>
                    {r.requests} requests · {r.pours} orders
                  </p>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </details>
  );
}
function Comparison({
  plan,
  bar,
  data,
  preview,
}: {
  plan: Plan;
  bar: Bar;
  data: AdvisorData;
  preview?: (layout: number[]) => void;
}) {
  const { money } = useUnits();
  return (
    <article className={panel}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-lg font-semibold">
            {signed(plan.net)} drinks · {plan.gained.length} gained · {plan.lost.length} lost
          </h3>
          <p className={muted}>
            {plan.gained.filter((r) => r.featured).length} featured additions ·{" "}
            {plan.cost === null ? "Price unknown" : money(plan.cost) + " in new bottles"}
          </p>
        </div>
        {preview && <Button onClick={() => preview(plan.layout)}>Preview</Button>}
      </div>
      {plan.layout.map(
        (id, i) =>
          id !== bar.current[i] && (
            <p key={i}>
              #{data.slots[i].id} · {bar.name(bar.current[i])} → <strong>{bar.name(id)}</strong>
            </p>
          )
      )}
      <Drinks title="Original match restored" list={plan.improved} bar={bar} layout={plan.layout} />
      <Drinks title="Original match lost" list={plan.downgraded} bar={bar} layout={bar.current} />
      <Drinks
        title="Requires guest approval"
        list={bar.menu(plan.layout).filter((r) => bar.asksGuest(r, plan.layout))}
        bar={bar}
        layout={plan.layout}
      />
      <Drinks title="Unlocked" list={plan.gained} bar={bar} layout={plan.layout} />
      <Drinks title="Removed" list={plan.lost} bar={bar} layout={bar.current} />
    </article>
  );
}
function Ranking({
  data,
  bar,
  goal,
  locks,
  depth,
  event,
  preview,
}: {
  data: AdvisorData;
  bar: Bar;
  goal: Goal;
  locks: number[];
  depth: number;
  event: number[];
  preview: (layout: number[]) => void;
}) {
  const [plans, setPlans] = useState<Plan[]>();
  const [error, setError] = useState(false);
  useEffect(() => {
    const worker = new Worker(new URL("../../lib/advisor.worker.ts", import.meta.url), {
      type: "module",
    });
    worker.onmessage = (e) => setPlans(e.data);
    worker.onerror = () => setError(true);
    worker.postMessage({ snapshot: data, goal, locks, depth, event });
    return () => worker.terminate();
  }, [data, goal, locks, depth, event]);
  if (error) return <p role="alert">Could not compare layouts. Reload to retry.</p>;
  if (!plans) return <p role="status">Comparing bottle combinations…</p>;
  if (!plans.length)
    return (
      <p>
        No improvement found with these settings.{" "}
        {goal === "Budget"
          ? "Add bottle prices in Ingredients."
          : goal === "Event"
            ? "Choose drinks in Event planner."
            : goal === "Guest demand"
              ? "This needs recent orders or unavailable drink requests."
              : goal === "Automatic"
                ? "Only recipes without hand ingredients or preparation count."
                : "Try unlocking a slot or changing the number of bottles."}
      </p>
    );
  return plans.map((plan, i) => <Comparison key={i} {...{ plan, bar, data, preview }} />);
}
function Planner({ data, refresh }: { data: AdvisorData; refresh: () => void }) {
  const bar = useMemo(() => inventory(data), [data]);
  const [tab, go] = useState<Tab>("Overview");
  const [locks, lock] = useState<number[]>([]);
  const [goal, aim] = useState<Goal>("Variety");
  const [depth, limit] = useState(1);
  const [event, select] = useState<number[]>([]);
  const [draft, edit] = useState<number[]>();
  const [query, search] = useState("");
  const [guests, setGuests] = useState(20),
    [rounds, setRounds] = useState(2),
    [reserve, setReserve] = useState(10);
  const { money } = useUnits();
  const layout = draft ?? bar.current;
  const preview = (ids: number[]) => {
    edit(ids);
    go("Simulator");
  };
  const eventPlan = useMemo(() => bar.eventPlan(event, locks), [bar, event, locks]);
  const supplies = [...new Set(data.recipes.flatMap((r) => Object.keys(r.manual)))].sort();
  const demand = data.recipes.filter((r) => r.requests).sort((a, b) => b.requests - a.requests);
  const shopping = bar.shopping(event, eventPlan.required, guests * rounds, reserve);
  const top = useMemo(() => bar.suggestions("Variety", locks, 1)[0], [bar, locks]);
  const redundant = useMemo(
    () =>
      bar.current.flatMap((id, index) => {
        if (!id) return [];
        const plan = bar.assess(bar.current.map((k, i) => (i === index ? 0 : k)));
        return plan.lost.length ? [] : [{ index, id, plan }];
      }),
    [bar]
  );
  const selectable = data.bottles
    .filter((b) => b.pumpable)
    .sort((a, b) => a.name.localeCompare(b.name));
  const review = data.recipes.flatMap((r) =>
    Object.keys(r.needs).flatMap((k) => {
      if (
        r.choices?.[k]?.mode === "exact" ||
        bar.routesFor(r, +k).some((ids) => ids.every((id) => bar.current.includes(id)))
      )
        return [];
      const related = data.bottles.filter(
        (b) =>
          b.id === +k ||
          b.review.includes(+k) ||
          b.alternatives.some((ids) => ids.length === 1 && ids[0] === +k)
      );
      const options = bar.current.filter(
        (id) =>
          id &&
          related.some(
            (b) =>
              b.id === id ||
              b.review.includes(id) ||
              b.alternatives.some((ids) => ids.length === 1 && ids[0] === id)
          )
      );
      return options.length ? [{ r, k, options }] : [];
    })
  );
  const shoppingLines = shopping.map((item) => {
    const state = data.pantry[item.label];
    const quantity = item.ml ? item.ml + " ml needed" : "Check quantity";
    const stock = item.manual
      ? state === true
        ? "in stock"
        : state === false
          ? "out of stock"
          : "untracked"
      : item.stock === null
        ? "level unknown"
        : item.stock + " ml on hand";
    const buy =
      item.manual && state === true
        ? "Verify quantity"
        : item.short
          ? (item.count ? item.count + " × " + item.size + " ml" : item.short + " ml") +
            " · " +
            (item.cost ? money(item.cost) : "price unknown")
          : item.ml
            ? "Covered"
            : "Verify by hand";
    return [item.label, quantity, stock, buy];
  });
  return (
    <div className="space-y-5 text-sm">
      <nav className="flex flex-wrap gap-1" aria-label="Inventory tools">
        {tabs.map((t) => (
          <Button
            key={t}
            variant={tab === t ? "default" : "ghost"}
            aria-pressed={tab === t}
            onClick={() => go(t)}
          >
            {t}
          </Button>
        ))}
      </nav>
      {tab === "Overview" && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {[
              [bar.baseline.length + " / " + data.recipes.length, "Drinks available"],
              [bar.current.filter(Boolean).length + " / " + data.slots.length, "Loaded pumps"],
              [bar.unused.length, "Unused bottles"],
              [supplies.filter((k) => data.pantry[k] === false).length, "Pantry shortages"],
            ].map(([n, label]) => (
              <div className={panel} key={label}>
                <div className="text-2xl font-semibold">{n}</div>
                {label}
              </div>
            ))}
          </div>
          <Drinks
            title="Included above with guest approval"
            list={bar.baseline.filter((r) => bar.asksGuest(r, bar.current))}
            bar={bar}
            layout={bar.current}
          />
          {top && (
            <>
              <h2 className="text-lg font-semibold">Best single change for variety</h2>
              <Comparison plan={top} {...{ bar, data, preview }} />
            </>
          )}
          {redundant.length > 0 && (
            <details className={panel}>
              <summary className="cursor-pointer font-medium">
                Pumps you could free individually · {redundant.length}
              </summary>
              <p>
                Each removal keeps the drinks on the menu. Some may require guest approval. Preview
                before combining changes.
              </p>
              {redundant.map(({ index, id, plan }) => (
                <div key={index} className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    #{data.slots[index].id} · {bar.name(id)} · {plan.downgraded.length} preferred
                    matches lost
                  </span>
                  <Button
                    variant="outline"
                    disabled={locks.includes(data.slots[index].id)}
                    onClick={() => preview(plan.layout)}
                  >
                    Preview removal
                  </Button>
                </div>
              ))}
            </details>
          )}
          <div className={panel}>
            <h2 className="text-lg font-semibold">Refill priorities</h2>
            <p className={muted}>
              Usable volume above the empty threshold. Days left use average daily pours over 30
              days. Serving estimates assume each drink gets the remaining stock to itself.
            </p>
            {bar.health.map((h) => (
              <div key={h.id} className="grid grid-cols-2 gap-1 border-t pt-3 md:grid-cols-3">
                <strong>{bar.name(h.id)}</strong>
                <span>{h.ml === null ? "Level unknown" : Math.floor(h.ml) + " ml"}</span>
                <span>{h.days === null ? "No forecast" : h.days.toFixed(1) + " days left"}</span>
                <div className="col-span-full">
                  <Drinks
                    title={h.restore.length ? "Refill unlocks" : "At risk"}
                    list={h.restore.length ? h.restore : h.lost}
                    bar={bar}
                    layout={h.restore.length ? [...bar.current, h.id] : bar.current}
                  />
                </div>
              </div>
            ))}
            {bar.unused.length > 0 && (
              <p>Unused by current drinks · {bar.unused.map(bar.name).join(", ")}</p>
            )}
            <Drinks
              title="Available drinks and serving estimates"
              list={bar.baseline}
              bar={bar}
              layout={bar.current}
            />
          </div>
          <div className={panel}>
            <h2 className="font-semibold">Unavailable drink requests · 30 days</h2>
            <p className={muted}>
              Exact searches and card opens count once per drink per browser each day.
            </p>
            {demand.length
              ? demand.map((r) => (
                  <p key={r.id}>
                    {r.name} · {r.requests} requests · {r.pours} orders
                  </p>
                ))
              : "No requests yet."}
          </div>
        </>
      )}
      {["Recommendations", "Simulator", "Event planner"].includes(tab) && (
        <details className={panel}>
          <summary className="cursor-pointer font-medium">
            Keep pumps unchanged · {locks.length} locked
          </summary>
          <div className="grid gap-3 sm:grid-cols-3">
            {data.slots.map((s, i) => (
              <label key={s.id}>
                <input
                  type="checkbox"
                  checked={locks.includes(s.id)}
                  onChange={() => {
                    lock(toggle(locks, s.id));
                    if (!locks.includes(s.id))
                      edit(layout.map((id, j) => (j === i ? bar.current[i] : id)));
                  }}
                />{" "}
                #{s.id} · {bar.name(bar.current[i])}
              </label>
            ))}
          </div>
        </details>
      )}
      {(tab === "Recommendations" || tab === "Shopping list") &&
        review.some((x) => tab === "Recommendations" || event.includes(x.r.id)) && (
          <details className={panel}>
            <summary className="cursor-pointer font-medium">
              Before buying · review related bottles already loaded
            </summary>
            <p>
              These matches are unapproved. Check flavor and strength before approving an
              alternative in{" "}
              <Link className="underline" to="/admin/drinks">
                Recipes
              </Link>
              .
            </p>
            {review
              .filter((x) => tab === "Recommendations" || event.includes(x.r.id))
              .map(({ r, k, options }) => (
                <p key={r.id + "-" + k}>
                  {r.name} needs {bar.name(+k)} · review {options.map(bar.name).join(", ")}
                </p>
              ))}
          </details>
        )}
      {tab === "Recommendations" && (
        <>
          <div className="flex flex-wrap gap-3">
            <label>
              Optimize for{" "}
              <select className={field} value={goal} onChange={(e) => aim(e.target.value as Goal)}>
                {objectives.map((g) => (
                  <option key={g}>{g}</option>
                ))}
              </select>
            </label>
            <label>
              Changes{" "}
              <select className={field} value={depth} onChange={(e) => limit(+e.target.value)}>
                {[1, 2, 3].map((n) => (
                  <option key={n} value={n}>
                    {n} bottle{n === 1 ? "" : "s"}
                  </option>
                ))}
                <option value={0}>Full layout</option>
              </select>
            </label>
          </div>
          <p className={muted}>
            Single changes compare every eligible bottle. Larger searches estimate the best
            combinations. Budget ranks net gains per unit of known cost. Guest demand uses 30 days
            of orders and requests. Event uses your {event.length} selected drinks.
          </p>
          <Ranking
            key={JSON.stringify([goal, depth, locks, event, data.pantry])}
            {...{ data, bar, goal, locks, event, preview }}
            depth={depth || data.slots.length}
          />
        </>
      )}
      {tab === "Simulator" && (
        <>
          <div className="flex items-center justify-between">
            <p>Preview only. Physical pumps stay unchanged.</p>
            <Button variant="outline" onClick={() => edit(undefined)}>
              Reset
            </Button>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {data.slots.map((s, i) => (
              <label key={s.id} className="grid gap-1">
                Pump {s.id} · {bar.name(bar.current[i])}
                <select
                  className={field}
                  disabled={locks.includes(s.id)}
                  value={layout[i]}
                  onChange={(e) => edit(layout.map((v, j) => (i === j ? +e.target.value : v)))}
                >
                  <option value={0}>Empty</option>
                  {selectable.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
          <Comparison plan={bar.assess(layout)} {...{ data, bar }} />
          <Drinks title="Proposed menu" list={bar.menu(layout)} bar={bar} layout={layout} />
          <details className={panel}>
            <summary className="cursor-pointer">Substitutions requiring review</summary>
            <p>
              These products never count toward a parent ingredient until approved in{" "}
              <Link className="underline" to="/admin/ingredients">
                Ingredients
              </Link>
              .
            </p>
            {data.bottles
              .filter((b) => b.review.length)
              .map((b) => (
                <p key={b.id}>
                  {b.name} · {b.review.map(bar.name).join(", ")}
                </p>
              ))}
          </details>
        </>
      )}
      {(tab === "Shopping list" || tab === "Event planner") && (
        <Drinks
          title="Plan assumes guest approval"
          list={data.recipes.filter(
            (r) => event.includes(r.id) && bar.asksGuest(r, eventPlan.required)
          )}
          bar={bar}
          layout={eventPlan.required}
        />
      )}
      {tab === "Event planner" && (
        <>
          <div className={panel}>
            <div className="flex flex-wrap items-center gap-3">
              <input
                className={field}
                type="search"
                aria-label="Filter recipes"
                placeholder="Find a drink"
                value={query}
                onChange={(e) => search(e.target.value)}
              />
              <strong>{event.length} selected</strong>
              <Button variant="ghost" onClick={() => select([])}>
                Clear
              </Button>
            </div>
            <div className="grid max-h-64 gap-3 overflow-y-auto sm:grid-cols-2 lg:grid-cols-3">
              {data.recipes
                .filter((r) => r.name.toLowerCase().includes(query.toLowerCase()))
                .map((r) => (
                  <label key={r.id}>
                    <input
                      type="checkbox"
                      checked={event.includes(r.id)}
                      onChange={() => select(toggle(event, r.id))}
                    />{" "}
                    {r.name}
                  </label>
                ))}
            </div>
          </div>
          {!!event.length && (
            <div className={panel}>
              <h2 className="text-lg font-semibold">
                {eventPlan.limited ? "Estimated minimum" : "Minimum"} · {eventPlan.required.length}{" "}
                bottles including locked stock
              </h2>
              {!eventPlan.possible ? (
                <p>No approved bottle combination covers this selection.</p>
              ) : (
                <>
                  <p>
                    Loaded ·{" "}
                    {eventPlan.required
                      .filter((id) => bar.current.includes(id))
                      .map(bar.name)
                      .join(", ") || "None"}
                  </p>
                  <p>
                    To load ·{" "}
                    {eventPlan.required
                      .filter((id) => !bar.current.includes(id))
                      .map(bar.name)
                      .join(", ") || "None"}
                  </p>
                  <p>
                    By hand ·{" "}
                    {eventPlan.manual
                      .map((k) => k + (data.pantry[k] === false ? " (out)" : ""))
                      .join(", ") || "None"}
                  </p>
                  {eventPlan.short ? (
                    <p>
                      Short by {eventPlan.short} pump slots. Unlock pumps or split service into
                      batches.
                    </p>
                  ) : (
                    <>
                      <Drinks
                        title="Bonus drinks"
                        list={eventPlan.bonus}
                        bar={bar}
                        layout={eventPlan.layout}
                      />
                      <Button onClick={() => preview(eventPlan.layout)}>Preview layout</Button>
                    </>
                  )}
                  <Button className="ml-2" variant="outline" onClick={() => go("Shopping list")}>
                    Plan quantities
                  </Button>
                </>
              )}
            </div>
          )}
        </>
      )}
      {tab === "Shopping list" && (
        <>
          <div className="flex flex-wrap items-center gap-3">
            {[
              { label: "Guests", value: guests, set: setGuests },
              { label: "Drinks per guest", value: rounds, set: setRounds },
              { label: "Reserve %", value: reserve, set: setReserve },
            ].map((x) => (
              <label className="grid gap-1" key={x.label}>
                {x.label}
                <input
                  type="number"
                  min={0}
                  className={field + " w-32"}
                  value={x.value}
                  onChange={(e) => x.set(Math.max(0, +e.target.value))}
                />
              </label>
            ))}
            <Button variant="outline" onClick={() => go("Event planner")}>
              Choose drinks ({event.length})
            </Button>
          </div>
          {event.length > 0 && eventPlan.possible ? (
            <div className={panel}>
              <h2 className="text-lg font-semibold">
                {guests * rounds} servings ·{" "}
                {money(shopping.reduce((sum, x) => sum + (x.cost ?? 0), 0))} known costs
              </h2>
              <p className={muted}>
                Equal portions across selected drinks, plus reserve. Unknown levels count as zero.
                Check manual supplies before buying. Unpriced items are excluded from the subtotal.
              </p>
              {shoppingLines.map(([label, ...cols]) => (
                <div key={label} className="grid grid-cols-2 gap-2 border-t pt-3 md:grid-cols-4">
                  <strong>{label}</strong>
                  {cols.map((c, i) => (
                    <span key={i}>{c}</span>
                  ))}
                </div>
              ))}
              <a
                className="underline"
                download="bartendro-shopping.txt"
                href={
                  "data:text/plain;charset=utf-8," +
                  encodeURIComponent(shoppingLines.map((line) => line.join(" · ")).join("\n"))
                }
              >
                Download list
              </a>
            </div>
          ) : (
            <p>Choose recipes with a valid bottle combination in Event planner.</p>
          )}
        </>
      )}
      {tab === "Pantry" && (
        <div className={panel}>
          <p>
            Track hand additions and supplies identified in the preparation instructions. Untracked
            items are assumed available. Marking an item out immediately blocks affected drinks.
          </p>
          {supplies.map((k) => (
            <div
              className="flex flex-wrap items-center justify-between gap-3 border-t pt-3"
              key={k}
            >
              <div>
                <strong>{k}</strong>
                <Drinks
                  title="Recipes"
                  list={data.recipes.filter((r) => Object.hasOwn(r.manual, k))}
                  bar={bar}
                  layout={bar.current}
                />
              </div>
              <select
                className={field}
                aria-label={k}
                value={String(data.pantry[k] ?? "unknown")}
                onChange={async (e) => {
                  const v = e.target.value;
                  try {
                    await setPantry(k, v === "unknown" ? null : v === "true");
                    refresh();
                  } catch {
                    toast.error("Could not save stock");
                  }
                }}
              >
                <option value="unknown">Untracked</option>
                <option value="true">In stock</option>
                <option value="false">Out of stock</option>
              </select>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
export default function OptimizePage() {
  const { data, error, refresh } = useInventory();
  return (
    <PageShell
      title="Optimize"
      width="columns"
      actions={
        <Button variant="outline" onClick={refresh}>
          Refresh
        </Button>
      }
    >
      {error && <p role="alert">Could not refresh inventory. Check the connection and retry.</p>}
      {data ? (
        <Planner
          key={data.slots.map((s) => s.id + "-" + s.bottle + "-" + s.empty).join(",")}
          data={data}
          refresh={refresh}
        />
      ) : (
        !error && "Reading inventory…"
      )}
    </PageShell>
  );
}
