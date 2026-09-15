import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { fetchPours, fetchUsers } from "@/api";
import type { PourEntry, UserAccount } from "@/types";
import PourList from "@/components/PourList";
import Avatar from "@/components/Avatar";
import { useUnits } from "@/hooks/useUnits";
import { Button } from "@/components/ui/button";
import { RefreshCw } from "lucide-react";

/**
 * What the machine has poured, in the order it poured it.
 *
 * The reports page answers "how much" -- totals, top drinks, a chart. This
 * answers "what happened", which is the question actually asked during a
 * party: did that go through, what did they have, whose was the one that
 * failed.
 *
 * Staff rather than admin. Somebody asking is usually the person holding the
 * shaker, and knowing what has been poured is working the bar rather than
 * configuring it.
 */

const PAGE = 100;

export default function OrdersPage() {
  const [pours, setPours] = useState<PourEntry[] | null>(null);
  const [cost, setCost] = useState(0);
  const [priced, setPriced] = useState(0);
  const [more, setMore] = useState(false);
  const [limit, setLimit] = useState(PAGE);
  const [people, setPeople] = useState<UserAccount[]>([]);
  const [who, setWho] = useState(0);
  const [busy, setBusy] = useState(false);
  const units = useUnits();

  /**
   * Read the log.
   *
   * Nothing is set synchronously here, so the effect below can call it
   * without kicking off a cascading render -- every setState is inside a
   * promise callback. The spinner on the refresh button is started by
   * whoever pressed it instead, which is the only time it is worth showing:
   * the first load already has the page's own spinner.
   */
  const load = useCallback(() => {
    return fetchPours({ userId: who || undefined, limit })
      .then((history) => {
        setPours(history.pours);
        setMore(history.more);
        setCost(history.cost);
        setPriced(history.priced);
      })
      .catch((err) => toast.error((err as Error).message))
      .finally(() => setBusy(false));
  }, [who, limit]);

  useEffect(() => {
    load();
  }, [load]);

  const refresh = () => {
    setBusy(true);
    load();
  };

  // Only people who have actually drunk something are worth filtering by, but
  // the list has to come from somewhere -- and a guest who poured nothing is
  // not interesting here.
  useEffect(() => {
    fetchUsers()
      .then(setPeople)
      .catch(() => undefined);
  }, []);

  const drinkers = people.filter((p) => p.role === "guest" || p.last_seen > 0);

  // Only worth a line at all once somebody has put a price on a bottle. And
  // only worth calling a total when every drink in the list has one -- a sum
  // over half the rows presented as "spent" is a number somebody will quote.
  const showCost = priced > 0;
  const whole = pours !== null && priced === pours.length;

  return (
    <div className="mx-auto max-w-lg space-y-4 px-4 py-6">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-2xl font-bold">Orders</h2>
        <Button variant="ghost" size="icon" aria-label="Refresh" disabled={busy} onClick={refresh}>
          <RefreshCw className={`h-4 w-4 ${busy ? "animate-spin" : ""}`} />
        </Button>
      </div>

      {drinkers.length > 0 && (
        <div className="flex gap-2 overflow-x-auto pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          <Button
            size="sm"
            variant={who === 0 ? "default" : "secondary"}
            className="shrink-0"
            onClick={() => setWho(0)}
          >
            Everyone
          </Button>
          {drinkers.map((person) => (
            <Button
              key={person.id}
              size="sm"
              variant={who === person.id ? "default" : "secondary"}
              className="shrink-0 gap-2"
              onClick={() => setWho(person.id)}
            >
              <Avatar name={person.name} photo={person.photo} size={20} />
              {person.name}
            </Button>
          ))}
        </div>
      )}

      {showCost && (
        <div className="bg-card flex items-baseline justify-between rounded-lg border px-3 py-2">
          <span className="text-sm text-muted-foreground">
            {whole ? "Poured" : `Poured (${priced} of ${pours?.length} priced)`}
          </span>
          <span className="text-lg font-semibold tabular-nums">{units.money(cost)}</span>
        </div>
      )}

      {pours === null ? (
        <div className="flex justify-center pt-12">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
        </div>
      ) : (
        <>
          <PourList
            pours={pours}
            showWho={who === 0}
            showCost={showCost}
            empty={who === 0 ? "Nothing poured yet." : "Nothing for them yet."}
          />
          {more && (
            <Button
              variant="secondary"
              className="w-full"
              disabled={busy}
              onClick={() => setLimit((n) => n + PAGE)}
            >
              Show earlier
            </Button>
          )}
        </>
      )}
    </div>
  );
}
