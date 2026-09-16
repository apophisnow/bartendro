import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Music, Play, Trash2, Upload } from "lucide-react";
import { deleteSound, fetchSounds, uploadSound } from "@/api";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import type { Sound } from "@/types";
import { Button } from "@/components/ui/button";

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
    detail: "A tapped glass the machine already has a name for. Welcome back.",
  },
  {
    key: "sound_glass_unassigned",
    title: "An unassigned glass is tapped",
    detail:
      "A glass with nobody's name on it, so the welcome screen is about to ask. Staff scanning new glassware in do it on the Tag reader page and never hear this.",
  },
  {
    key: "sound_bac_cutoff",
    title: "The bar stops serving somebody",
    detail: "Being turned down in front of a room. The tone is the point.",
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

/** The option keys above, so assigning one is checked against the real list. */
type MomentKey = (typeof MOMENTS)[number]["key"];

export default function SoundsPage() {
  const { options, loading, commit } = useLiveOptions();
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

  const assign = async (key: MomentKey, url: string) => {
    await commit(key, url);
    await reloadDisplay();
  };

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
      toast.success(`${file.name} added. Put it on a moment to hear it.`);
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
    return (
      <div className="flex justify-center pt-12">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  const mine = sounds.filter((s) => s.uploaded);

  return (
    <div className="mx-auto max-w-2xl space-y-6 p-4">
      <section className="space-y-1">
        <h1 className="text-2xl font-bold">Sounds</h1>
        <p className="text-sm text-muted-foreground">
          What the machine says, and when. Every moment can be silent, which is a setting and not a
          fault.
        </p>
      </section>

      <section className="space-y-3">
        {MOMENTS.map((moment) => {
          const chosen = String(options[moment.key] ?? "");
          return (
            <div key={moment.key} className="rounded-lg border bg-card p-3">
              <div className="text-sm font-medium">{moment.title}</div>
              <p className="mt-0.5 text-xs text-muted-foreground">{moment.detail}</p>
              <div className="mt-2 flex items-center gap-2">
                <select
                  className="h-11 min-w-0 flex-1 rounded-md border bg-background px-2 text-sm"
                  value={chosen}
                  onChange={(e) => void assign(moment.key, e.target.value)}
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

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Your own sounds</h2>
        {mine.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Nothing uploaded yet. Anything you add shows up in every list above.
          </p>
        ) : (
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
        )}

        <input
          ref={picker}
          type="file"
          accept="audio/*"
          className="hidden"
          onChange={(e) => void add(e.target.files?.[0])}
        />
        <Button variant="secondary" disabled={busy} onClick={() => picker.current?.click()}>
          <Upload className="mr-1.5 h-4 w-4" />
          Add a sound
        </Button>
        <p className="text-xs text-muted-foreground">
          {/* Deleting frees every moment it was on, rather than leaving one
              pointing at a file that is not there. */}
          mp3 is the one every browser agrees on. Deleting a clip turns off any moment still using
          it.
        </p>
      </section>
    </div>
  );
}
