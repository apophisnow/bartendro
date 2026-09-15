import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { scanTag, claimGlass, uploadMyPhoto, watchScans } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import type { Glass } from "@/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Camera, Nfc } from "lucide-react";

/**
 * Tap your glass, over the top of the menu.
 *
 * A modal rather than a screen of its own, and the menu stays legible behind
 * it: somebody being asked who they are can see what they are being asked to
 * join, and the machine never looks like it has nothing to offer.
 *
 * It owns every tap that happens on the menu, because there is only one
 * sensible reaction to each and they differ:
 *
 *   claimed    they are logged in by the time this returns. Say hello and get
 *              out of the way -- the menu is where they were going.
 *   unclaimed  a glass with no name on it. Ask for one.
 *   unknown    nothing carries that tag, and nobody at a drinks menu can do
 *              anything about it. A message, not a screen.
 *
 * `required` is the machine's "log in before pouring" setting: with it on, the
 * overlay is up from the start and cannot be dismissed, because a menu you can
 * browse but not pour from is a worse answer than being asked for a name.
 */

type Stage =
  | { at: "waiting" }
  | { at: "unknown"; uid: string }
  /** `glass` is null for a tag the machine has not seen: claiming it is what
   *  brings the glass into existence, so there is nothing to show yet. */
  | { at: "welcome"; uid: string; glass: Glass | null }
  | { at: "hello"; name: string };

export default function WelcomeOverlay({ required }: { required: boolean }) {
  const [stage, setStage] = useState<Stage>({ at: "waiting" });
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [email, setEmail] = useState("");
  const [photo, setPhoto] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const camera = useRef<HTMLInputElement>(null);
  const { refresh } = useAuth();
  const { options: display } = useDisplayOptions();
  const guestsMayAdd = Boolean(display.guests_may_add_glasses);
  // Which fields the bar has asked for. A name is never among them: without
  // one there is nobody to attribute a drink to.
  const askPhoto = Boolean(display.ask_for_photo);
  const askEmail = Boolean(display.ask_for_email);
  const askPassword = Boolean(display.ask_for_password);

  const reset = useCallback(() => {
    setStage({ at: "waiting" });
    setName("");
    setPassword("");
    setEmail("");
    setPhoto(null);
  }, []);

  const close = useCallback(() => {
    setOpen(false);
    reset();
  }, [reset]);

  const handleTap = useCallback(
    async (uid: string) => {
      setBusy(true);
      try {
        const result = await scanTag(uid);
        if (result.status === "claimed") {
          setStage({ at: "hello", name: result.session.user });
          setOpen(true);
          // Refreshed after the greeting has been up for a moment: re-reading
          // the session is what lets the overlay go, and doing it first would
          // replace "Hello, Sam" with a drinks list before anybody read it.
          setTimeout(() => {
            refresh();
            close();
          }, 1600);
        } else if (result.status === "unclaimed" && result.glass) {
          setStage({ at: "welcome", uid: result.nfc_uid, glass: result.glass });
          setOpen(true);
        } else if (guestsMayAdd) {
          // A glass nobody has entered is not a dead end: say who you are and
          // it becomes yours. Beats finding a member of staff mid-party.
          setStage({ at: "welcome", uid: result.nfc_uid, glass: null });
          setOpen(true);
        } else {
          setStage({ at: "unknown", uid: result.nfc_uid });
          setOpen(true);
        }
      } catch (err) {
        toast.error((err as Error).message);
      } finally {
        setBusy(false);
      }
    },
    [close, guestsMayAdd, refresh]
  );

  useEffect(() => watchScans(handleTap), [handleTap]);

  const claim = async (uid: string) => {
    if (!name.trim()) return toast.error("We need a name to put on it");
    setBusy(true);
    try {
      const result = await claimGlass({
        nfc_uid: uid,
        name: name.trim(),
        ...(password ? { password } : {}),
        ...(email.trim() ? { email: email.trim() } : {}),
      });
      // After the claim, because the claim is what creates the guest and a
      // picture needs a row to belong to. A photo that will not upload is not
      // a reason to undo somebody's evening, so it only warns.
      if (photo) {
        try {
          await uploadMyPhoto(photo);
        } catch (err) {
          toast.error((err as Error).message);
        }
      }
      setStage({ at: "hello", name: result.session.user });
      setTimeout(() => {
        refresh();
        close();
      }, 1600);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const showing = open || required;
  if (!showing) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-background/70 p-4 backdrop-blur-md"
      role="dialog"
      aria-modal="true"
      aria-label="Who is pouring"
    >
      <div className="w-full max-w-sm">
        {stage.at === "waiting" && (
          <div className="flex flex-col items-center gap-3 text-center">
            <Nfc
              className={`h-16 w-16 text-muted-foreground ${busy ? "animate-pulse" : ""}`}
              aria-hidden
            />
            <h2 className="text-2xl font-bold">Tap your glass</h2>
            <p className="text-sm text-muted-foreground">
              Hold it against the reader and the machine will know whose drinks are whose.
            </p>
          </div>
        )}

        {stage.at === "unknown" && (
          <Card>
            <CardHeader>
              <CardTitle>That glass is not on the list</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-sm text-muted-foreground">
              <p>
                Nothing here carries the tag <code className="font-mono">{stage.uid}</code>.
                Somebody behind the bar can add it.
              </p>
              <Button variant="secondary" className="w-full" onClick={required ? reset : close}>
                Try another glass
              </Button>
            </CardContent>
          </Card>
        )}

        {stage.at === "welcome" && (
          <Card>
            <CardHeader>
              <CardTitle>
                Welcome{stage.glass?.label ? ` — glass ${stage.glass.label}` : ""}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-5">
              <label className="block space-y-1">
                <span className="text-sm font-medium">What should we call you?</span>
                <Input
                  value={name}
                  autoFocus
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Sam"
                />
                <span className="block text-xs text-muted-foreground">
                  Been here before? Use the same name and you get your evening back.
                </span>
              </label>

              {askPhoto && (
                <div className="space-y-1">
                  <span className="text-sm font-medium">Photo</span>
                  <input
                    ref={camera}
                    type="file"
                    accept="image/*"
                    capture="user"
                    className="hidden"
                    onChange={(e) => setPhoto(e.target.files?.[0] ?? null)}
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    className="w-full"
                    onClick={() => camera.current?.click()}
                  >
                    <Camera className="mr-2 h-4 w-4" />
                    {photo ? "Retake" : "Take a photo"}
                  </Button>
                  {photo && (
                    <span className="block text-xs text-muted-foreground">{photo.name}</span>
                  )}
                </div>
              )}

              {askEmail && (
                <label className="block space-y-1">
                  <span className="text-sm font-medium">Email (optional)</span>
                  <Input
                    type="email"
                    autoComplete="email"
                    value={email}
                    placeholder="sam@example.com"
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </label>
              )}

              {askPassword && (
                <label className="block space-y-1">
                  <span className="text-sm font-medium">Password (optional)</span>
                  <Input
                    type="password"
                    autoComplete="new-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                  <span className="block text-xs text-muted-foreground">
                    Only worth setting if you want your name back without this glass — a different
                    tumbler, or your phone.
                  </span>
                </label>
              )}

              <div className="flex gap-2">
                {/* No way out while a login is required to pour: dismissing it
                    would leave a menu that refuses everything. */}
                <Button
                  variant="secondary"
                  className="flex-1"
                  onClick={required ? reset : close}
                  disabled={busy}
                >
                  {required ? "Not me" : "Cancel"}
                </Button>
                <Button
                  className="flex-1"
                  disabled={busy || !name.trim()}
                  onClick={() => claim(stage.uid)}
                >
                  {busy ? "..." : "That's me"}
                </Button>
              </div>
            </CardContent>
          </Card>
        )}

        {stage.at === "hello" && (
          <div className="flex flex-col items-center gap-2 text-center">
            <h2 className="text-3xl font-bold">Hello, {stage.name}</h2>
            <p className="text-sm text-muted-foreground">Pour something.</p>
          </div>
        )}
      </div>
    </div>
  );
}
