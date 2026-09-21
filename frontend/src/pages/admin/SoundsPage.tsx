import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Music, Play, Trash2, Upload } from "lucide-react";
import { deleteSound, fetchSounds, uploadSound } from "@/api";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import type { Sound } from "@/types";
import { Button } from "@/components/ui/button";
import HintButton from "@/components/HintButton";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";
import { SaveStatus } from "@/components/OptionRows";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

/**
 * What the machine says, and when.
 *
 * The bar is a room full of people who are mostly not looking at the tablet,
 * so a noise is often the only part of an answer that reaches the person it is
 * for. Which noise is a matter of taste and of how loud the room is, so it is
 * set here rather than shipped as somebody else's decision.
 *
 * Silence is one of the choices, on every moment, and the default for three of
 * the five. A machine that chirps at everything is worse than one that says
 * nothing, and a bar should be able to turn one moment off without turning the
 * rest off with it.
 *
 * Nothing here is assigned by uploading. Adding a clip and putting it on a
 * moment are two acts, because a file arriving is not the same as somebody
 * deciding where it goes.
 */

/** The moments the machine can make a noise at, in the order they happen. */
const MOMENTS = [
  {
    key: "sound_glass_claimed",
    title: "Somebody logs in with their glass",
    detail: "A tapped glass the machine already has a name for.",
  },
  {
    key: "sound_glass_unassigned",
    title: "An unassigned glass is tapped",
    detail:
      "A glass with nobody's name on it, so the welcome screen is about to ask. Staff scanning new glassware in do it on the Tag reader page and never hear this.",
  },
  {
    key: "sound_glass_scanned",
    title: "Staff scan a glass",
    detail:
      "Any tap on the glassware page, whichever mode is running. Confirmation that it landed, for somebody whose eyes are on the crate rather than the tablet.",
  },
  {
    key: "sound_bac_cutoff",
    title: "The bar stops serving somebody",
    detail: "A pour refused because the drinker is over the bar's limit.",
  },
  {
    key: "sound_lucky_drink",
    title: "A feeling lucky drink is poured",
    detail: "The drink the machine picked, once it has actually poured.",
  },
  {
    key: "sound_shot",
    title: "A shot is poured",
    detail: "A shot of tequila nobody asked for, and any shot poured on its own.",
  },
] as const;

// A moment's key being a real option key is checked by `commit`, which is
// generic over the options table -- so the alias that used to say so is gone.

export default function SoundsPage() {
  const { options, loading, saving, savedAt, commit } = useLiveOptions();
  // The menu reads these through the display options, which are fetched once.
  // Without this the kiosk in this same browser goes on playing the old clip.
  const { reload: reloadDisplay } = useDisplayOptions();
  const [sounds, setSounds] = useState<Sound[]>([]);
  const [busy, setBusy] = useState(false);
  const picker = useRef<HTMLInputElement>(null);

  const load = () =>
    fetchSounds()
      .then(setSounds)
      .catch((err: Error) => toast.error(err.message));

  useEffect(() => {
    // Loaded once: the list only changes when this page changes it, and
    // those paths reload it themselves.
    void load();
  }, []);

  // Which is true of this page's own writes, and not of a clip uploaded from
  // the tablet at the bar while this page is open on the laptop.
  useLiveRefresh(() => void load());

  /** Played straight, not through useSound: the click is the gesture. */
  const preview = (url: string) => {
    if (!url) return;
    void new Audio(url).play().catch(() => toast.error("That clip would not play"));
  };

  const add = async (file: File | undefined) => {
    if (!file) return;
    setBusy(true);
    try {
      await uploadSound(file);
      await load();
      toast.success(`${file.name} added`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
      if (picker.current) picker.current.value = "";
    }
  };

  const remove = async (sound: Sound) => {
    setBusy(true);
    try {
      await deleteSound(sound.url);
      await Promise.all([load(), reloadDisplay()]);
      toast.success(`${sound.name} deleted.`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (loading || !options) {
    return <Waiting />;
  }

  const mine = sounds.filter((s) => s.uploaded);

  return (
    // Adding a clip is the one thing on this page that is not a choice between
    // clips, so it sits beside the heading rather than under the list it feeds.
    <PageShell
      title="Sounds"
      width="wide"
      actions={
        <>
          <input
            ref={picker}
            type="file"
            accept="audio/*"
            className="hidden"
            onChange={(e) => void add(e.target.files?.[0])}
          />
          <Button variant="secondary" disabled={busy} onClick={() => picker.current?.click()}>
            <Upload className="mr-1.5 h-4 w-4" />
            Add custom sound
          </Button>
        </>
      }
    >
      <section className="space-y-3">
        {MOMENTS.map((moment) => {
          const chosen = String(options[moment.key] ?? "");
          return (
            <div key={moment.key} className="rounded-lg border bg-card p-3">
              <div className="inline-flex items-center gap-1 text-sm font-medium">
                {moment.title}
                <HintButton label={moment.title} hint={moment.detail} />
              </div>
              <div className="mt-2 flex items-center gap-2">
                <select
                  className="h-11 min-w-0 flex-1 rounded-md border bg-background px-2 text-sm"
                  value={chosen}
                  onChange={(e) => void commit(moment.key, e.target.value)}
                  aria-label={moment.title}
                >
                  <option value="">Silent</option>
                  {sounds.map((sound) => (
                    <option key={sound.url} value={sound.url}>
                      {sound.name}
                      {sound.uploaded ? "" : " (shipped)"}
                    </option>
                  ))}
                </select>
                <Button
                  variant="secondary"
                  size="sm"
                  className="min-h-11"
                  disabled={!chosen}
                  onClick={() => preview(chosen)}
                  aria-label={`Play the sound for: ${moment.title}`}
                >
                  <Play className="h-4 w-4" />
                </Button>
              </div>
            </div>
          );
        })}
      </section>

      {/* Only once there is something to show. A clip that has been uploaded
          is already in every list above; this is where it is heard on its own
          and thrown away, which needs no explaining. */}
      {mine.length > 0 && (
        <section>
          <ul className="space-y-2">
            {mine.map((sound) => (
              <li key={sound.url} className="flex items-center gap-2 rounded-lg border bg-card p-2">
                <Music className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
                <span className="min-w-0 flex-1 truncate text-sm">{sound.name}</span>
                <Button
                  variant="secondary"
                  size="sm"
                  className="min-h-11"
                  onClick={() => preview(sound.url)}
                  aria-label={`Play ${sound.name}`}
                >
                  <Play className="h-4 w-4" />
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  className="min-h-11"
                  disabled={busy}
                  onClick={() => void remove(sound)}
                  aria-label={`Delete ${sound.name}`}
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* This writes the same options table as the menu, settings and tags
          pages, all of which say so. Choosing a clip and getting no
          acknowledgement is the one of the four that felt broken. */}
      <SaveStatus saving={saving} savedAt={savedAt} />
    </PageShell>
  );
}
