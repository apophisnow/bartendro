import { useEffect, useState } from "react";
import { toast } from "sonner";
import { FlaskConical } from "lucide-react";
import { fetchShots, pourShot } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useSound } from "@/hooks/useSound";
import { useUnits } from "@/hooks/useUnits";
import { overflows } from "@/lib/fill";
import type { ShotOption } from "@/types";
import { Button } from "@/components/ui/button";
import MainNav from "@/components/MainNav";

/**
 * A shot, poured by whoever is standing at the machine.
 *
 * Shotbot mode was a setting for a long time before it was a screen: it sat in
 * the options table, in the settings page and in the payload the drinks screen
 * reads, and nothing anywhere acted on it. The reason it could not was that
 * every list of what is plumbed in was staff-only, so a guest at the menu had
 * no way to discover the machine even had tequila in it.
 *
 * One press, no confirmation. A shot is one bottle and one measure -- there is
 * nothing to choose and so nothing to confirm, and a machine that asks twice
 * teaches people to stop reading. What it does do is say how big one is before
 * they press, because that is the part they cannot see.
 *
 * An empty bottle stays on the list, greyed out. "We have that and it has run
 * out" is an answer; a bottle vanishing looks like the machine forgetting it.
 */
export default function ShotsPage() {
  const [shots, setShots] = useState<ShotOption[]>([]);
  const [size, setSize] = useState(0);
  const [loading, setLoading] = useState(true);
  const [pouring, setPouring] = useState(0);
  const { session } = useAuth();
  const { options: display } = useDisplayOptions();
  const units = useUnits();
  const shotSound = useSound(String(display.sound_shot ?? ""));

  useEffect(() => {
    fetchShots()
      .then((list) => {
        setShots(list.shots);
        setSize(list.shot_size_ml);
      })
      .catch((err: Error) => toast.error(err.message))
      .finally(() => setLoading(false));
  }, []);

  // A shot is small, so this almost never bites -- but a thimble is a glass
  // too, and the machine knows how big theirs is.
  const tooBig = overflows(size, session.glass_capacity_ml);

  const pour = async (shot: ShotOption) => {
    setPouring(shot.ingredient_id);
    try {
      await pourShot(shot.ingredient_id);
      shotSound();
      toast.success(`${shot.name} poured!`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setPouring(0);
    }
  };

  return (
    <>
      <MainNav />
      <div className="mx-auto max-w-2xl space-y-4 p-4">
        <section className="space-y-1">
          <h1 className="text-2xl font-bold">Shots</h1>
          <p className="text-sm text-muted-foreground">
            {size > 0
              ? `One press, ${units.volume(size)}, straight in the glass. No countdown.`
              : "One press, straight in the glass. No countdown."}
          </p>
        </section>

        {tooBig && (
          <p className="rounded-lg border bg-card p-3 text-sm text-muted-foreground">
            A {units.volume(size)} shot will not fit the {units.volume(session.glass_capacity_ml)}{" "}
            glass you are holding. Find a bigger one.
          </p>
        )}

        {loading ? (
          <div className="flex justify-center pt-8">
            <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
          </div>
        ) : shots.length === 0 ? (
          <p className="py-8 text-center text-muted-foreground">
            Nothing is plumbed in yet. Somebody behind the bar can load a bottle.
          </p>
        ) : (
          <ul className="grid gap-2 sm:grid-cols-2">
            {shots.map((shot) => (
              <li key={shot.ingredient_id}>
                <Button
                  variant="secondary"
                  className="h-auto min-h-16 w-full justify-start gap-3 px-3 py-3 text-left"
                  disabled={!shot.available || tooBig || pouring !== 0}
                  onClick={() => void pour(shot)}
                >
                  <FlaskConical className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-base font-medium">{shot.name}</span>
                    <span className="block text-xs text-muted-foreground">
                      {pouring === shot.ingredient_id
                        ? "Pouring — hold still"
                        : shot.available
                          ? "Tap to pour"
                          : "Run out"}
                    </span>
                  </span>
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  );
}
