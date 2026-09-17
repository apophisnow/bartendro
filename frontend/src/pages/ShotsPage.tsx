import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { useNavigate } from "react-router-dom";
import { FlaskConical, Martini, Sparkles } from "lucide-react";
import { fetchShots, pourShot } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useSound } from "@/hooks/useSound";
import { useUnits } from "@/hooks/useUnits";
import { useTheme } from "@/context/ThemeContext";
import { themedImage } from "@/formula";
import { overflows } from "@/lib/fill";
import { pickLucky } from "@/lib/lucky";
import { useMayPour } from "@/hooks/useMayPour";
import type { ShotOption } from "@/types";
import { Button } from "@/components/ui/button";
import MainNav from "@/components/MainNav";
import Waiting from "@/components/Waiting";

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
  // So feeling lucky twice running does not hand back the same bottle, which
  // reads as the button having done nothing.
  const [lastPoured, setLastPoured] = useState(0);
  const { session } = useAuth();
  const navigate = useNavigate();
  const { options: display } = useDisplayOptions();
  const { may: mayPour, why: whyNot, refusal } = useMayPour();
  const { resolved: theme } = useTheme();
  const units = useUnits();
  const shotSound = useSound(String(display.sound_shot ?? ""));

  /** What is plumbed in and how much a shot is. Re-read after every pour. */
  const load = useCallback((quietly = false) => {
    fetchShots()
      .then((list) => {
        setShots(list.shots);
        setSize(list.shot_size_ml);
      })
      .catch((err: Error) => {
        // A refresh that fails is not worth a red box over a page that is
        // already showing a list. The first load is, since there is nothing.
        if (!quietly) toast.error(err.message);
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => load(), [load]);

  // A shot is small, so this almost never bites -- but a thimble is a glass
  // too, and the machine knows how big theirs is.
  const tooBig = overflows(size, session.glass_capacity_ml);
  const pourable = shots.filter((shot) => shot.available);

  const pour = async (shot: ShotOption) => {
    setPouring(shot.ingredient_id);
    try {
      await pourShot(shot.ingredient_id);
      setLastPoured(shot.ingredient_id);
      shotSound();
      toast.success(`${shot.name} poured!`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setPouring(0);
      // A shot comes off the count, and the one that empties a bottle takes
      // it off the list. Without this the row stays pressable and the next
      // press is a refusal nobody was warned about.
      load(true);
    }
  };

  // No top bar of its own: AppLayout renders one for every page that does not
  // have controls belonging in its slot, and this has none.
  /** A bottle nobody chose. Poured on the spot, like every other press here. */
  const surprise = () => {
    const pool = pourable.map((shot) => ({ ...shot, id: shot.ingredient_id }));
    const pick = pickLucky(pool, pool.find((s) => s.id === lastPoured) ?? null);
    if (pick) void pour(pick);
  };

  // Its own top bar, and so on AppLayout's OWN_TOP_BAR list: these two
  // belong in the bar's slot, in the row the menu keeps them in.
  return (
    <>
      <MainNav>
        <div className="flex flex-wrap items-center gap-2">
          {/* The other half of the pair on the menu: one button each way, in the
            same place, so the two screens read as two views of one machine
            rather than as a page and a detour off it. */}
          <Button variant="outline" size="lg" className="shrink-0" onClick={() => navigate("/")}>
            <Martini className="mr-1.5 h-4 w-4" />
            Drinks
          </Button>

          {/* Here too, meaning the same thing and pouring a bottle instead of a
            recipe. No modal: every other press on this page pours where it
            stands, and one button asking first would only look like a fault. */}
          {mayPour && display.show_feeling_lucky && pourable.length > 0 && (
            <Button
              variant="outline"
              size="lg"
              className="shrink-0"
              disabled={tooBig || pouring !== 0}
              onClick={surprise}
            >
              <Sparkles className="mr-1.5 h-4 w-4" />
              <span className="hidden sm:inline">Feeling lucky</span>
              <span className="sm:hidden">Lucky</span>
            </Button>
          )}
        </div>
      </MainNav>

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

        {/* Every row on this page is a pour button -- there is no card to
            read, no recipe, nothing but the press. So a screen that may not
            pour gets the reason instead of a list of dead buttons. */}
        {whyNot !== null && (
          <p className="rounded-lg border bg-card p-3 text-sm text-muted-foreground">{refusal}</p>
        )}

        {!mayPour ? null : loading ? (
          <Waiting />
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
                  {/* The bottle, when the catalogue has a picture of it. A
                      shelf is recognised by its labels long before its words,
                      and the drawn glass stands in where there is none. */}
                  {themedImage(shot.image_light, shot.image_dark, theme) ? (
                    <img
                      src={themedImage(shot.image_light, shot.image_dark, theme)}
                      alt=""
                      className="h-10 w-10 shrink-0 rounded object-cover"
                    />
                  ) : (
                    <FlaskConical className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
                  )}
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-base font-medium">{shot.name}</span>
                    <span className="block text-xs text-muted-foreground">
                      {pouring === shot.ingredient_id
                        ? "Pouring — hold still"
                        : shot.available
                          ? "Tap to pour"
                          : "Empty"}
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
