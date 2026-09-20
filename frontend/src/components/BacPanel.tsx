import { useState } from "react";
import { toast } from "sonner";
import { fetchMyBac } from "@/api";
import { useUnits } from "@/hooks/useUnits";
import { assumptionNote, band, hoursUntilUnder, warningFor } from "@/lib/bac";
import { formatBac, formatSoberIn } from "@/lib/units";
import type { BacEstimate } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import PinGate from "@/components/PinGate";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { Beaker } from "lucide-react";

/**
 * "Show my BAC", and everything that has to be said around it.
 *
 * Behind a button rather than on the page, deliberately. A figure that is
 * simply there is a readout; a figure somebody asked for is an answer to a
 * question they chose to ask, and the asking is where the explanation of what
 * it is fits without being a wall of text nobody reads.
 *
 * The disclaimer is not decoration and is not collapsible. This is a guess,
 * shown on a machine that will pour another one, worked out from what left the
 * bottles rather than from what anybody drank -- and somebody will read it as
 * permission to drive if it is allowed to look like an instrument.
 */
export default function BacPanel() {
  const [estimate, setEstimate] = useState<BacEstimate | null>(null);
  const [busy, setBusy] = useState(false);
  const units = useUnits();
  const { options: display } = useDisplayOptions();

  const show = async () => {
    setBusy(true);
    try {
      setEstimate(await fetchMyBac());
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const tone = estimate ? band(estimate.bac) : null;
  const cutoff = Number(display.bac_cutoff ?? 0);
  const wait = estimate ? hoursUntilUnder(estimate, cutoff) : null;
  const warned = estimate ? warningFor(estimate.bac, Number(display.bac_warn ?? 0), cutoff) : null;
  const assumed = estimate ? assumptionNote(estimate, units.weight(estimate.weight_lb)) : null;

  return (
    <PinGate>
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">How you are doing</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {estimate === null ? (
            <>
              <p className="text-xs text-muted-foreground">
                A rough guess at your blood alcohol, from what this machine has poured you tonight.
              </p>
              <Button variant="secondary" size="sm" disabled={busy} onClick={show}>
                <Beaker className="mr-2 h-4 w-4" />
                {busy ? "Working it out..." : "Show my BAC"}
              </Button>
            </>
          ) : (
            <>
              <div className="text-center">
                <p className={`text-5xl font-bold tabular-nums ${tone?.tone}`}>
                  {formatBac(estimate.bac)}
                </p>
                <p className="pt-1 text-sm font-medium">{tone?.label}</p>
                {/* What that stage is described as doing to a person, from the
                  published chart. The number on its own means nothing to
                  anybody who has not looked one up. */}
                {tone?.effect && (
                  <p className="pt-1 text-sm text-muted-foreground">{tone.effect}</p>
                )}
              </div>

              {/* The bar's warning level, where it has been passed. Only one
                  of these two can ever show: past the cutoff there is a wait
                  to report and the warning gives way to it. */}
              {warned !== null && (
                <p className="rounded-md border border-dashed bg-card p-3 text-center text-sm">
                  {warned}
                </p>
              )}

              {/* Said here as well as at the moment of refusal, so somebody can
                see it coming rather than only discover it. */}
              {wait !== null && (
                <p className="rounded-md border border-dashed bg-card p-3 text-center text-sm">
                  The bar stops serving at {cutoff.toFixed(3)}. Ask again in about{" "}
                  <span className="font-medium">{formatSoberIn(wait)}</span>.
                </p>
              )}

              <dl className="grid grid-cols-3 gap-2 text-center text-sm">
                <div>
                  <dt className="text-xs text-muted-foreground">Drinks</dt>
                  <dd className="font-medium tabular-nums">{estimate.drinks.toFixed(1)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">Poured</dt>
                  <dd className="font-medium tabular-nums">{estimate.pours}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">Back to zero</dt>
                  <dd className="font-medium tabular-nums">
                    {formatSoberIn(estimate.sober_in_hours)}
                  </dd>
                </div>
              </dl>

              {/* Bordered rather than small grey text under the fold. Whoever
                is reading the big number has to read this too. */}
              <div className="bg-card space-y-2 rounded-md border border-dashed p-3 text-xs text-muted-foreground">
                <p className="font-medium text-foreground">
                  This is a toy. It is not a breathalyser.
                </p>
                <p>
                  It is arithmetic on what this machine poured into your glass — not on what you
                  drank, when you drank it, what you ate, or anything you had somewhere else. A real
                  drink takes half an hour or more to reach your blood; this assumes it is instant,
                  so it reads high early and it can read low later.
                </p>
                <p className="font-medium text-foreground">
                  Never use this to decide whether to drive.
                </p>
                {assumed && <p>{assumed}</p>}
              </div>

              <Button variant="ghost" size="sm" disabled={busy} onClick={show}>
                Work it out again
              </Button>
            </>
          )}
        </CardContent>
      </Card>
    </PinGate>
  );
}
