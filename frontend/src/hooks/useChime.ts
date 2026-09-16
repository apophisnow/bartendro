import { useCallback, useEffect, useRef } from "react";

/**
 * The noise the reader used to make.
 *
 * The reader has a speaker of its own, and on this machine it is disconnected
 * -- so the chime a guest hears is this one, coming out of the tablet they are
 * standing in front of. It is an acknowledgement and nothing more: it says the
 * glass was read, not that the read meant anything good. A tag the machine has
 * never seen still chimes, because "did it read?" is the question somebody
 * holding a glass against a reader is asking.
 *
 * The awkward part is that browsers will not make a sound until somebody has
 * touched the page, and a kiosk sitting on the welcome screen has been touched
 * by nobody. Left alone that makes the first tap of the evening silent, which
 * looks exactly like a broken file. So the first gesture of any kind is spent
 * priming the clip muted, and every play after that is allowed.
 */

/** What counts as permission to make a noise. Any one of them will do. */
const UNLOCK_EVENTS = ["pointerdown", "keydown", "touchstart"] as const;

export function useChime(src: string): () => void {
  const audio = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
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
      console.warn("chime refused:", err);
    });
  }, []);
}
