import MenuImage from "@/components/MenuImage";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { useNavigate } from "react-router-dom";
import { Martini, Sparkles } from "lucide-react";
import { fetchShots, pourShot } from "@/api";
import { useBacWarning } from "@/hooks/useBacWarning";
import { useCutOff, type CutOff } from "@/hooks/useCutOff";
import CutOffModal from "@/components/CutOffModal";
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
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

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
/** How long the machine goes on pointing at the bottle it picked. */
const GLOW_SECONDS = 8;

export default function ShotsPage() {
  const [shots, setShots] = useState<ShotOption[]>([]);
  const [size, setSize] = useState(0);
  const [loading, setLoading] = useState(true);
  const [pouring, setPouring] = useState(0);
  // So feeling lucky twice running does not hand back the same bottle, which
  // reads as the button having done nothing.
  const [lastPoured, setLastPoured] = useState(0);
  //: Which bottle the machine picked for itself, and is still pointing at.
  //: Only ever set by the lucky button: a shot somebody chose needs no telling
  //: which one they chose.
  const [lucky, setLucky] = useState(0);
  const { session } = useAuth();
  const navigate = useNavigate();
  const { options: display } = useDisplayOptions();
  const { may: mayPour, why: whyNot, refusal } = useMayPour();
  const { resolved: theme } = useTheme();
  const units = useUnits();
  const shotSound = useSound(String(display.sound_shot ?? ""));
  // Where the estimate has got to, said after a pour when the bar asked.
  const warnIfPastTheLevel = useBacWarning();
  const lookIntoRefusal = useCutOff();
  const [cutOff, setCutOff] = useState<CutOff | null>(null);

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

  useLiveRefresh(() => load(true));

  // A shot is small, so this almost never bites -- but a thimble is a glass
  // too, and the machine knows how big theirs is.
  const tooBig = overflows(size, session.glass_capacity_ml);
  const pourable = shots.filter((shot) => shot.available);

  const pour = async (shot: ShotOption, chosenByTheMachine = false) => {
    if (!chosenByTheMachine) setLucky(0);
    setPouring(shot.ingredient_id);
    try {
      await pourShot(shot.ingredient_id);
      setLastPoured(shot.ingredient_id);
      shotSound();
      toast.success(`${shot.name} poured!`);
      // A shot is a drink for this purpose. Same rule, same hook.
      void warnIfPastTheLevel();
    } catch (err) {
      // The bar's own limit is not a fault, and never was on this page: a
      // shot was refused with the same red toast as a broken pump. The menu
      // has explained itself since the cutoff existed, and there is no reason
      // a shot should not.
      const refused = await lookIntoRefusal();
      if (refused === "handled") return setPouring(0);
      if (refused) {
        setCutOff(refused);
        return setPouring(0);
      }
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
    if (!pick) return;
    // Set before the pour rather than after it: the press and the answer
    // should not be separated by a round trip to the machine.
    setLucky(pick.ingredient_id);
    void pour(pick, true);
  };

  // The glow is an answer to "which one did it pick?", and that question stops
  // being live once somebody has done something else. It goes on the next
  // press -- which is the guest choosing for themselves, so there is nothing
  // left to point at -- and otherwise after long enough to have read it.
  useEffect(() => {
    if (!lucky) return;
    const forget = window.setTimeout(() => setLucky(0), GLOW_SECONDS * 1000);
    return () => window.clearTimeout(forget);
  }, [lucky]);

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

      <div className="mx-auto max-w-5xl space-y-4 p-4">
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
          /* Laid out like the menu, because it is the same machine and the
             same gesture. A row of text was a list of things the bar has; a
             wall of bottles is a shelf, which is what somebody deciding on a
             shot is actually looking at. */
          <ul className="flex flex-wrap justify-center gap-4">
            {shots.map((shot) => {
              const bottle = themedImage(shot.image_light, shot.image_dark, theme);
              return (
                <li key={shot.ingredient_id}>
                  {/* A drink card, in the one shape a bottle needs: the picture
                      edge to edge, the name on a pane across the foot of it,
                      and a footer strip under that. The chrome is the Card's
                      own -- its background, its ring, its rounding -- written
                      out here because the whole tile is the press, and a Card
                      with a Button wrapped round it is two things claiming the
                      same rectangle.

                      What it replaces was a secondary button with the picture
                      inset by its padding, which read as a bottle in a frame
                      on a page of frames rather than as a shelf. */}
                  <Button
                    variant="secondary"
                    className={`h-auto w-40 flex-col items-stretch gap-0 overflow-hidden rounded-xl bg-card p-0 text-card-foreground ring-1 ring-foreground/10 whitespace-normal hover:bg-card sm:w-[200px] ${
                      shot.ingredient_id === lucky ? "lucky-glow" : ""
                    }`}
                    disabled={!shot.available || tooBig || pouring !== 0}
                    onClick={() => void pour(shot)}
                  >
                    <span className="relative block w-full">
                      {bottle ? (
                        <>
                          {/* Filled and cropped, as the menu does it: at arm's
                              length across a bar the label is all anybody
                              reads, and a picture held off the edges by a
                              margin is a picture of a margin. */}
                          <MenuImage
                            src={bottle}
                            alt=""
                            className="aspect-square w-full object-cover"
                          />
                          <span className="absolute inset-x-0 bottom-0 block bg-card-solid/75 px-3 py-2 text-lg leading-tight font-semibold text-balance backdrop-blur-md supports-[backdrop-filter]:bg-card-solid/45">
                            {shot.name}
                          </span>
                        </>
                      ) : (
                        /* No picture, so the word is what somebody recognises
                           it by and the tile is made of that instead. A grid of
                           identical martini glasses would be a picture of
                           nothing, said fifteen times. */
                        <span className="flex aspect-square w-full items-center justify-center px-3">
                          <span className="line-clamp-4 text-center text-lg leading-tight font-semibold text-balance">
                            {shot.name}
                          </span>
                        </span>
                      )}
                    </span>
                    {/* The menu's footer, holding what this screen has instead
                        of a pour button: on a page where the tile is the press,
                        the line that says so belongs where the press would be. */}
                    <span className="w-full border-t bg-muted/50 px-3 py-2.5 text-center text-sm text-muted-foreground">
                      {pouring === shot.ingredient_id
                        ? "Pouring — hold still"
                        : shot.ingredient_id === lucky
                          ? "The machine picked this"
                          : shot.available
                            ? "Tap to pour"
                            : "Empty"}
                    </span>
                  </Button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* The bar's own limit, declining kindly -- the same card the menu
          shows, because it is the same refusal. */}
      {cutOff && (
        <CutOffModal
          estimate={cutOff.estimate}
          instead={cutOff.instead}
          cutoff={Number(display.bac_cutoff ?? 0)}
          onClose={() => setCutOff(null)}
        />
      )}
    </>
  );
}
