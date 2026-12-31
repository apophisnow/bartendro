import type { AdvisorData, AdvisorRecipe } from "@/types";

export const objectives = [
  "Variety",
  "Recipe fidelity",
  "Popular",
  "IBA classics",
  "Guest demand",
  "Automatic",
  "Budget",
  "Event",
] as const;
export type Goal = (typeof objectives)[number];
export type Plan = {
  layout: number[];
  added: number[];
  improved: AdvisorRecipe[];
  downgraded: AdvisorRecipe[];
  gained: AdvisorRecipe[];
  lost: AdvisorRecipe[];
  score: number;
  cost: number | null;
  net: number;
};

function unique(ids: number[]) {
  return [...new Set(ids.filter(Boolean))];
}

export function inventory(data: AdvisorData) {
  const bottles = new Map(data.bottles.map((b) => [b.id, b]));
  const name = (id: number) => bottles.get(id)?.name ?? "Empty";
  const current = data.slots.map((s) => (s.empty ? 0 : s.bottle));
  const manualMissing = (r: AdvisorRecipe) =>
    Object.keys(r.manual).filter((k) => data.pantry[k] === false);
  function routesFor(r: AdvisorRecipe, k: number) {
    const rule = r.choices?.[k];
    if (rule?.mode === "exact") return [[k]];
    const normal = bottles.get(k)?.alternatives ?? [[k]];
    if (!rule) return normal;
    const first = normal.find((ids) => ids.length === 1 && ids[0] === rule.preferred);
    return [
      ...(first ? [first] : []),
      ...normal.filter((x) => x !== first),
      ...(rule.alternatives ?? []).map((id) => [id]),
      ...(rule.guest_alternatives ?? []).map((id) => [id]),
    ];
  }
  const requirements = data.recipes.map((r) => ({
    r,
    pantry: manualMissing(r),
    needs: Object.keys(r.needs)
      .map(Number)
      .map((k) => routesFor(r, k)),
  }));
  const route = (options: number[][], have: Set<number>) =>
    options.find((ids) => ids.every((id) => have.has(id)));
  const menu = (layout: number[]) => {
    const have = new Set(layout);
    return requirements
      .filter((d) => !d.pantry.length && d.needs.every((n) => route(n, have)))
      .map((d) => d.r);
  };
  function asksGuest(r: AdvisorRecipe, layout: number[]) {
    const have = new Set(layout);
    return Object.entries(r.choices ?? {}).some(([k, c]) => {
      const used = route(routesFor(r, +k), have);
      return used?.length === 1 && c.guest_alternatives?.includes(used[0]);
    });
  }
  const baseline = menu(current);
  const live = new Set(baseline);
  const unused = current.filter((id) => id && !baseline.some((d) => d.flows[id] > 0));
  const preferred = data.recipes.filter((r) =>
    Object.values(r.choices ?? {}).some((c) => c.mode === "prefer" || c.guest_alternatives?.length)
  );
  const faithful = (r: AdvisorRecipe, layout: number[]) =>
    !asksGuest(r, layout) &&
    Object.entries(r.choices ?? {}).every(
      ([k, c]) =>
        c.mode !== "prefer" ||
        routesFor(r, +k).some(
          (ids) => ids.length === 1 && ids[0] === c.preferred && layout.includes(ids[0])
        )
    );
  function assess(layout: number[], goal: Goal = "Variety", event: number[] = []): Plan {
    const next = menu(layout),
      available = new Set(next);
    const gained = next.filter((r) => !live.has(r)),
      lost = baseline.filter((r) => !available.has(r));
    const added = unique(layout.filter((id) => !current.includes(id)));
    const cost = added.every((id) => (bottles.get(id)?.price ?? 0) > 0)
      ? added.reduce((total, id) => total + bottles.get(id)!.price, 0)
      : null;
    function weight(r: AdvisorRecipe) {
      switch (goal) {
        case "Popular":
          return 1 + (r.rank ? 51 - r.rank : 0);
        case "IBA classics":
          return r.classic ? 1 : 0;
        case "Guest demand":
          return r.pours + r.requests;
        case "Automatic":
          return !r.preparation && !Object.keys(r.manual).length ? 1 : 0;
        case "Event":
          return event.includes(r.id) ? 1 : 0;
        default:
          return 1;
      }
    }
    const common = preferred.filter((r) => live.has(r) && available.has(r));
    const improved = common.filter((r) => !faithful(r, current) && faithful(r, layout));
    const downgraded = common.filter((r) => faithful(r, current) && !faithful(r, layout));
    const net = gained.length - lost.length;
    const score =
      goal === "Automatic"
        ? next.filter((r) => weight(r) && !asksGuest(r, layout)).length -
          baseline.filter((r) => weight(r) && !asksGuest(r, current)).length
        : goal === "Recipe fidelity"
          ? improved.length -
            downgraded.length +
            gained.filter((r) => preferred.includes(r) && faithful(r, layout)).length -
            lost.filter((r) => preferred.includes(r) && faithful(r, current)).length
          : goal === "Budget"
            ? cost === null
              ? -Infinity
              : net / Math.max(cost, Number.EPSILON)
            : gained.reduce((s, r) => s + weight(r), 0) - lost.reduce((s, r) => s + weight(r), 0);
    return { layout, added, improved, downgraded, gained, lost, net, score, cost };
  }

  function suggestions(goal: Goal, locks: number[], depth: number, event: number[] = []) {
    const eligible = requirements.filter(
      (d) => !d.pantry.length && (goal !== "Event" || event.includes(d.r.id))
    );
    const candidates = unique(eligible.flatMap((d) => d.needs.flat(2))).filter(
      (id) => !current.includes(id)
    );
    const compare = (a: Plan, b: Plan) =>
      b.score - a.score ||
      b.net - a.net ||
      a.lost.length - b.lost.length ||
      a.added.length - b.added.length;
    // Evaluate every legal single swap. For larger layouts retain several
    // distinct bottle sets at each depth so useful pairs can survive a tie.
    let frontier = [assess(current, goal, event)];
    const best: Plan[] = [];
    for (let step = 1; step <= depth; step++) {
      const options = new Map<string, Plan>();
      for (const p of frontier) {
        const replace = p.layout
          .map((id, i) => ({ id, i }))
          .filter(({ i, id }) => !locks.includes(data.slots[i].id) && !p.added.includes(id));
        const free = replace.find((x) => !x.id);
        for (const add of candidates) {
          if (p.layout.includes(add)) continue;
          let winner: Plan | undefined;
          for (const { i } of free ? [free] : replace) {
            const layout = p.layout.slice();
            layout[i] = add;
            const trial = assess(layout, goal, event);
            if (!winner || compare(trial, winner) < 0) winner = trial;
          }
          if (!winner) continue;
          const key = winner.added
            .slice()
            .sort((a, b) => a - b)
            .join(",");
          const old = options.get(key);
          if (!old || compare(winner, old) < 0) options.set(key, winner);
        }
      }
      frontier = [...options.values()].sort(compare);
      if (!frontier.length) break;
      if (step === depth || depth > 3) best.push(...frontier.slice(0, depth > 3 ? 1 : 10));
      frontier = frontier.slice(0, depth > 3 ? 4 : 12);
    }
    return best
      .filter((p) => p.score > 0)
      .sort(compare)
      .slice(0, 10);
  }

  // Fold a guest's choices into joint requirements. A bottle can satisfy
  // multiple recipes, including through a permitted category substitution.
  function eventPlan(selected: number[], locks: number[]) {
    const targets = requirements.filter((d) => selected.includes(d.r.id));
    const fixed = unique(current.filter((_, i) => locks.includes(data.slots[i].id)));
    const slots = current.length - locks.length;
    let sets = [fixed];
    const extra = (set: number[]) => set.filter((id) => !current.includes(id)).length;
    let limited = false;
    for (const options of targets.flatMap((d) => d.needs)) {
      const combined = new Map<string, number[]>();
      for (const set of sets)
        for (const opt of options) {
          const v = unique([...set, ...opt]).sort((a, b) => a - b);
          combined.set(v.join(","), v);
        }
      sets = [...combined.values()].sort((a, b) => a.length - b.length || extra(a) - extra(b));
      if (sets.length > 512) {
        limited = true;
        sets = sets.slice(0, 512);
      }
    }
    const required = sets[0] ?? [];
    const layout = current.slice();
    const replaceable = layout
      .map((id, i) => ({ id, i }))
      .filter(
        ({ id, i }) =>
          !locks.includes(data.slots[i].id) &&
          (!required.includes(id) || fixed.includes(id) || layout.indexOf(id) !== i)
      );
    for (const add of required.filter((k) => !layout.includes(k))) {
      replaceable.sort(
        (a, b) =>
          Number(!!a.id) - Number(!!b.id) ||
          Number(unused.includes(b.id)) - Number(unused.includes(a.id))
      );
      const pos = replaceable.shift();
      if (pos) layout[pos.i] = add;
    }
    const short = Math.max(0, required.length - fixed.length - slots);
    return {
      required,
      layout,
      short,
      limited,
      possible: sets.length > 0,
      manual: [...new Set(targets.flatMap((d) => Object.keys(d.r.manual)))].sort(),
      bonus: menu(layout).filter((r) => !selected.includes(r.id)),
    };
  }

  function volume(id: number) {
    const slots = data.slots.filter((s) => s.bottle === id && !s.empty);
    if (slots.some((s) => s.remaining == null)) return null;
    return slots.reduce((v, s) => v + (s.remaining ?? 0), 0);
  }
  const health = unique(data.slots.map((s) => s.bottle))
    .map((id) => {
      const ml = volume(id),
        daily = data.slots.find((s) => s.bottle === id)!.daily;
      const lost = assess(current.map((k) => (k === id ? 0 : k))).lost;
      const restore = assess(current.map((k, i) => (data.slots[i].bottle === id ? id : k))).gained;
      return { id, ml, daily, days: ml != null && daily > 0 ? ml / daily : null, lost, restore };
    })
    .sort(
      (a, b) =>
        b.restore.length - a.restore.length ||
        (a.days ?? Infinity) - (b.days ?? Infinity) ||
        b.lost.length - a.lost.length
    );
  function servings(r: AdvisorRecipe) {
    const ratios = Object.entries(r.flows).map(([id, v]) => {
      const left = volume(+id);
      return left == null || v <= 0 ? null : Math.floor(left / v);
    });
    return ratios.length && ratios.every((x) => x != null)
      ? Math.min(...(ratios as number[]))
      : null;
  }
  function shopping(selected: number[], required: number[], servings: number, reserve: number) {
    const needs = new Map<string, { id: number; ml: number }>();
    const add = (label: string, id: number, ml: number) => {
      const prev = needs.get(label)?.ml ?? 0;
      needs.set(label, {
        id,
        ml: prev + ((ml * servings) / Math.max(1, selected.length)) * (1 + reserve / 100),
      });
    };
    for (const r of data.recipes.filter((d) => selected.includes(d.id))) {
      for (const [k, v] of Object.entries(r.needs)) {
        const choice = route(routesFor(r, +k), new Set(required));
        const shares = choice && bottles.get(+k)?.blends[choice.join(",")];
        if (shares && Object.keys(shares).length) {
          for (const [id, share] of Object.entries(shares)) add(name(+id), +id, v * share);
          continue;
        }
        const id = choice?.length === 1 ? choice[0] : +k;
        add(name(id), id, v);
      }
      for (const [k, v] of Object.entries(r.manual)) add(k, 0, v);
    }
    return [...needs]
      .map(([label, { id, ml }]) => {
        const b = bottles.get(id) ?? data.bottles.find((x) => x.name === label);
        const stock = id ? volume(id) : null;
        // Remove floating point noise before rounding up to whole bottles.
        ml = Number(ml.toFixed(6));
        const short = Math.max(0, Number((ml - (stock ?? 0)).toFixed(6)));
        const count =
          b?.size && short && (id || data.pantry[label] !== true) ? Math.ceil(short / b.size) : 0;
        return {
          label,
          ml: Math.ceil(ml),
          stock,
          short: Math.ceil(short),
          size: b?.size || 0,
          count,
          cost: count && b?.price ? count * b.price : null,
          manual: !id,
        };
      })
      .sort((a, b) => b.short - a.short);
  }
  return {
    bottles,
    routesFor,
    asksGuest,
    name,
    current,
    baseline,
    unused,
    menu,
    assess,
    suggestions,
    manualMissing,
    eventPlan,
    health,
    servings,
    shopping,
  };
}
