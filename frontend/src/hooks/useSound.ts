import { useCallback, useEffect, useRef } from "react";

/**
 * A short sound the machine can make.
 *
 * One clip per caller, loaded once and played on demand: the chime that says a
 * glass was read, the noise that goes with being cut off. The machine is a
 * tablet on a bar in a room full of people, so sound is often the only part of
 * an answer that reaches somebody who is not looking at it.
 *
 * Which clip is a setting, so `src` is whatever the bar has assigned to the
 * moment -- and blank is one of the answers. A bar that wants the machine to
 * shut up about something should be able to say so one moment at a time, so
 * nothing is loaded and playing is a no-op rather than a broken request for a
 * file called "".
 *
 * The awkward part is that browsers will not make a sound until somebody has
 * touched the page, and a kiosk left on the welcome screen has been touched by
 * nobody. Left alone that makes the first sound of the evening silent, which
 * looks exactly like a broken file. So the first gesture of any kind is spent
 * priming the clip inaudibly, and every play after that is allowed.
 */

/** What counts as permission to make a noise. Any one of them will do. */
const UNLOCK_EVENTS = ["pointerdown", "keydown", "touchstart"] as const;

export function useSound(src: string): () => void {
  const audio = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    if (!src) return;

    const sound = new Audio(src);
    sound.preload = "auto";
    audio.current = sound;

    const unlock = () => {
      // Silenced with the volume rather than with `muted`, which looks like
      // the obvious way to do this and does not work: browsers allow muted
      // playback unconditionally, so a muted play asks no permission and is
      // granted none. What earns an element the right to make a noise later
      // is real audible playback started inside a gesture -- turned down to
      // nothing here, and stopped again before a guest hears it.
      sound.volume = 0;
      void sound
        .play()
        .then(() => {
          sound.pause();
          sound.currentTime = 0;
          sound.volume = 1;
          // Only now, because this is the first moment it is known to have
          // worked. Giving up after one refusal would leave the machine
          // silent for the evening with no way back.
          stopListening();
        })
        .catch(() => {
          sound.volume = 1;
        });
    };

    const stopListening = () => {
      for (const event of UNLOCK_EVENTS) {
        window.removeEventListener(event, unlock, { capture: true });
      }
    };

    // Capture phase, like the idle clock: a tap inside a dialog is still
    // somebody touching the machine, and a listener on window would miss it.
    for (const event of UNLOCK_EVENTS) {
      window.addEventListener(event, unlock, { capture: true, passive: true });
    }

    return () => {
      stopListening();
      sound.pause();
      audio.current = null;
    };
  }, [src]);

  return useCallback(() => {
    const sound = audio.current;
    if (!sound) return;
    // Back to the start rather than layering a second clip over the first:
    // two glasses tapped in quick succession are two acknowledgements, not a
    // chord. The clip is longer than the gap between a fumbled double-tap.
    sound.currentTime = 0;
    // A tablet nobody has touched yet, or one turned down at the hardware,
    // simply stays quiet: never an error thrown at a guest. Logged, though,
    // because "no chime" is otherwise indistinguishable from a missing file
    // and there is nowhere else to look.
    void sound.play().catch((err) => {
      console.warn("sound refused:", src, err);
    });
  }, [src]);
}
