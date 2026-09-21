import { band, hoursUntilUnder } from "@/lib/bac";
import { formatBac, formatSoberIn } from "@/lib/units";
import type { BacEstimate } from "@/types";
import ModalShell from "@/components/ModalShell";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { GlassWater } from "lucide-react";

/**
 * The machine declining, kindly.
 *
 * The refusal itself happens on the server, which is the only place it can:
 * this is the part that makes being turned down by a drinks robot in front of
 * a room feel like a joke rather than a telling-off. The tone is the feature.
 *
 * It still says the number and how long the wait is, because a refusal nobody
 * can see the reason for is a machine that looks broken -- and "try again in
 * about an hour" is an answer, where "no" on its own is an argument.
 */
export default function CutOffModal({
  estimate,
  cutoff,
  instead,
  onClose,
}: {
  estimate: BacEstimate;
  cutoff: number;
  /** What was poured in its place, if anything was. */
  instead?: { poured: boolean; name: string };
  onClose: () => void;
}) {
  const wait = hoursUntilUnder(estimate, cutoff);
  const tone = band(estimate.bac);

  return (
    <ModalShell label="The bar has stopped serving you">
      <Card>
        <CardContent className="space-y-5 text-center">
          <GlassWater className="mx-auto h-14 w-14 text-primary" aria-hidden />

          <div className="space-y-2">
            <h2 className="text-2xl font-bold">Easy there friend</h2>
            {/* What actually poured, named, because the bar chooses it and
                may well have chosen ginger ale. The suggestion is what is
                left when nothing was: the sentence this card has always
                carried. */}
            <p className="text-lg text-muted-foreground">
              {!instead?.poured
                ? "May I suggest a glass of water?"
                : instead.name
                  ? `Here is a ${instead.name}.`
                  : // Poured, but nothing on the menu names it -- a bar's water
                    // is often in no recipe. Saying so vaguely beats naming it
                    // wrongly or claiming nothing happened.
                    "Something soft is in your glass."}
            </p>
          </div>

          <div className="space-y-1 rounded-lg border bg-card p-3">
            <p className={`text-3xl font-bold tabular-nums ${tone.tone}`}>
              {formatBac(estimate.bac)}
            </p>
            <p className="text-xs text-muted-foreground">
              estimated, from {estimate.pours} {estimate.pours === 1 ? "pour" : "pours"} tonight.
              The bar stops at {formatBac(cutoff)}.
            </p>
          </div>

          {wait !== null && (
            <p className="text-sm text-muted-foreground">
              Ask again in about <span className="font-medium">{formatSoberIn(wait)}</span>.
            </p>
          )}

          <Button className="w-full" onClick={onClose}>
            Fair enough
          </Button>
        </CardContent>
      </Card>
    </ModalShell>
  );
}
