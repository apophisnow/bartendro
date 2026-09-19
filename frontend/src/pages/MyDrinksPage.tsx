import { useEffect, useState } from "react";
import { toast } from "sonner";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import { emailMyEvening, fetchMe, fetchMyPours } from "@/api";
import PinGate from "@/components/PinGate";
import PourList from "@/components/PourList";
import Waiting from "@/components/Waiting";
import { Button } from "@/components/ui/button";
import { Mail } from "lucide-react";
import type { PourEntry, UserAccount } from "@/types";

/**
 * What you have had tonight.
 *
 * Its own screen rather than a card on the account page, where it was: an
 * evening's drinking is fifty rows on a good night, and it sat underneath the
 * settings -- so the page it shared grew without limit and everything actually
 * settable on it was above a scroll nobody reaches. Two things that are
 * nothing alike were on one page because both are about you.
 *
 * Behind the same PIN gate as the account. A found glass logs somebody in as
 * its owner, and a list of what that person has been drinking all evening is
 * exactly the kind of thing the gate is for.
 */

/** Long enough for a night, short enough to hand a phone over the bar. */
const HOW_MANY = 50;

export default function MyDrinksPage() {
  const [drinks, setDrinks] = useState<PourEntry[] | null>(null);
  const [me, setMe] = useState<UserAccount | null>(null);
  const [posting, setPosting] = useState(false);

  useEffect(() => {
    // Failing quietly to an empty list rather than to an error: a page that
    // will not load because the history did not is worse than one that says
    // there is nothing here.
    fetchMyPours(HOW_MANY)
      .then((history) => setDrinks(history.pours))
      .catch(() => setDrinks([]));
    // Only for the address to offer to send it to. Nothing else on this page
    // needs the account, so a failure here takes the button away and not the
    // list.
    fetchMe()
      .then(setMe)
      .catch(() => undefined);
  }, []);

  // A drink poured at the machine while this is open on a phone at the table.
  useLiveRefresh(() => {
    fetchMyPours(HOW_MANY)
      .then((history) => setDrinks(history.pours))
      .catch(() => undefined);
  });

  const send = async () => {
    setPosting(true);
    try {
      const said = await emailMyEvening();
      if (said.ok) toast.success(said.message);
      else toast.error(said.message);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setPosting(false);
    }
  };

  return (
    <PinGate>
      <div className="mx-auto max-w-lg space-y-4 px-4 py-6">
        <h1 className="text-2xl font-bold">Your drinks</h1>

        {drinks === null ? (
          <Waiting />
        ) : (
          <PourList
            pours={drinks}
            empty="Nothing yet. Tap your glass at the machine and the next one is yours."
          />
        )}

        {/* Only when the bar has a mail server and this person has given an
            address. Asked for rather than sent: a machine that emails somebody
            because they tapped a glass is one nobody taps twice. The refusal,
            when the machine has been set up since this page loaded, comes back
            as a sentence rather than an error. */}
        {me?.email && drinks !== null && drinks.length > 0 && (
          <Button
            variant="secondary"
            size="sm"
            className="w-full"
            disabled={posting}
            onClick={send}
          >
            <Mail className="mr-2 h-4 w-4" />
            {posting ? "Sending..." : `Email this to ${me.email}`}
          </Button>
        )}
      </div>
    </PinGate>
  );
}
