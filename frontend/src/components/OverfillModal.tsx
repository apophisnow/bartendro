import { CupSoda } from "lucide-react";
import { useUnits } from "@/hooks/useUnits";
import { totalMl, type Pour } from "@/lib/fill";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

/**
 * The drink is bigger than the glass in their hand.
 *
 * Caught here rather than at the pumps, because the useful moment is before
 * anything is poured: the machine knows how big the glass is the instant it
 * knows whose it is, so there is no reason to fill a tumbler to the brim and
 * put the rest on the bar to find out.
 *
 * What it offers is the same drink smaller, in the proportions it was written
 * in -- never the full measure with something left out, which would be a
 * different drink under the first one's name. When even that cannot be done
 * without losing an ingredient there is nothing to offer, and saying so
 * plainly beats pouring something nobody ordered.
 *
 * The server refuses an overfilling pour regardless. This is what stops a
 * guest ever meeting that refusal.
 */
export default function OverfillModal({
  drinkName,
  wanted,
  capacity,
  fits,
  onPour,
  onClose,
}: {
  drinkName: string;
  /** What the drink comes to, in ml. */
  wanted: number;
  /** What the glass holds, in ml. */
  capacity: number;
  /** The same drink at a size that fits, or null when there is no such size. */
  fits: Pour[] | null;
  onPour: (pours: Pour[]) => void;
  onClose: () => void;
}) {
  const units = useUnits();
  const smaller = fits ? totalMl(fits) : 0;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-background/70 p-4 backdrop-blur-md"
      role="dialog"
      aria-modal="true"
      aria-label="That drink is bigger than your glass"
    >
      <Card className="w-full max-w-sm">
        <CardContent className="space-y-5 text-center">
          <CupSoda className="mx-auto h-14 w-14 text-primary" aria-hidden />

          <div className="space-y-2">
            <h2 className="text-2xl font-bold">That won't fit</h2>
            <p className="text-lg text-muted-foreground">
              {drinkName} is {units.volume(wanted)}, and the glass you are holding takes{" "}
              {units.volume(capacity)}.
            </p>
          </div>

          {fits ? (
            <>
              <p className="text-sm text-muted-foreground">
                The machine can pour {units.volume(smaller)} of it instead — the same drink, mixed
                the same way, in the size that fits.
              </p>
              <div className="flex flex-col gap-2">
                <Button className="w-full" onClick={() => onPour(fits)}>
                  Pour {units.volume(smaller)} instead
                </Button>
                <Button variant="secondary" className="w-full" onClick={onClose}>
                  Not that
                </Button>
              </div>
            </>
          ) : (
            <>
              {/* Nothing to offer: shrunk this far, something in it rounds away
                  to nothing, and a drink with an ingredient missing is not the
                  drink on the menu. */}
              <p className="text-sm text-muted-foreground">
                It cannot be made small enough without leaving something out, which would be a
                different drink. Find a bigger glass, or pick something shorter.
              </p>
              <Button className="w-full" onClick={onClose}>
                Fair enough
              </Button>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
