import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { scanTag, claimGlass, provePin, uploadMyPhoto, watchScans } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useSound } from "@/hooks/useSound";
import { useIdle } from "@/hooks/useIdle";
import { SEXES } from "@/types";
import type { ClaimableKind, Vessel, Sex } from "@/types";
import { useUnits } from "@/hooks/useUnits";
import { asking, shouldAskAgain, shouldShow, tapsHappenHere } from "@/lib/welcome";
import ModalShell from "@/components/ModalShell";
import ImageCropper from "@/components/ImageCropper";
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
 *   container  a bottle off the back of the machine. Say what it is, so a
 *              wrong tag reads as a wrong tag.
 *   unknown    nothing carries that tag, and nobody at a drinks menu can do
 *              anything about it. A message, not a screen.
 *
 * `mustLogin` is the machine's "log in before pouring" setting, and the two
 * settings want opposite things from this modal:
 *
 *   on   nothing pours without a name, so the question is up from the moment
 *        there is nobody to answer it -- including the moment somebody logs
 *        out, by hand or by the idle clock.
 *   off  anybody may pour, so the same modal in front of the menu is only in
 *        the way. It waits for the machine to be left alone and then invites
 *        the next person to tap, which is worth having because a drink poured
 *        by a glass nobody tapped is a drink attributed to nobody.
 *
 * Either way it can be waved away, because somebody who only wants to read the
 * menu should be able to, and because a screen with no way past it also has no
 * way to the button staff log in with.
 *
 * Waving it away is not permanent. With the setting off it comes back on the
 * next quiet spell. With it on it comes back once whoever did it stops
 * touching the machine, on the same clock that logs an idle guest out: the
 * person who dismissed it has walked off, and the next one at the bar should
 * be asked who they are rather than inheriting a screen somebody else cleared.
 */

/** What a guest may say an unknown tag is. Never a bottle: those are entered
 *  behind the bar, by somebody who knows which pump they are standing at. */
const CLAIMABLE: { value: ClaimableKind; label: string }[] = [
  { value: "vessel", label: "A glass" },
  { value: "band", label: "My wristband" },
];

type Stage =
  | { at: "waiting" }
  | { at: "unknown"; uid: string }
  /** `glass` is null for a tag the machine has not seen: claiming it is what
   *  brings the glass into existence, so there is nothing to show yet.
   *
   *  `kinds` is what this bar lets an unknown tag become. Two of them and the
   *  form has to ask which is in their hand; one, and it already knows. */
  | { at: "welcome"; uid: string; vessel: Vessel | null; kinds?: string[] }
  /** A staff wristband. The band said who; the PIN is the part that proves
   *  it, because a tag's number is readable by any phone that gets near it. */
  | { at: "pin"; uid: string; name: string }
  /** A bottle off the back of the machine. Nobody is logged in and nothing is
   *  claimed -- saying what it is is the whole answer, and stocking happens on
   *  the dispensers page where somebody knows which pump they are at. */
  | { at: "bottle"; what: string }
  | { at: "hello"; name: string };

export default function WelcomeOverlay({ mustLogin }: { mustLogin: boolean }) {
  const [stage, setStage] = useState<Stage>({ at: "waiting" });
  const [open, setOpen] = useState(false);
  //: Waved away by somebody who only wants to read the menu. Cleared again the
  //: moment they stop reading it.
  const [waved, setWaved] = useState(false);
  const [name, setName] = useState("");
  //: A PIN the guest is setting on the way in, if the bar offers it. Not the
  //: one below, which is a staff member proving a band they already have.
  const [ownPin, setOwnPin] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [weight, setWeight] = useState("");
  const [sex, setSex] = useState<Sex>("");
  const [photo, setPhoto] = useState<File | null>(null);
  //: The shot just taken, until it has been placed in its circle. The claim is
  //: what creates the guest, so the picture waits here either way.
  const [crop, setCrop] = useState<{ src: string; name: string; file: File } | null>(null);
  //: And the shot itself, which travels with the circle so it can be framed
  //: again later -- cropping is subtraction, and the machine keeps both.
  const [taken, setTaken] = useState<File | null>(null);
  //: Which the guest says they are holding, when the bar has both kinds on.
  const [kind, setKind] = useState<ClaimableKind>("vessel");
  const [pin, setPin] = useState("");
  const [busy, setBusy] = useState(false);
  const camera = useRef<HTMLInputElement>(null);
  const { refresh, session } = useAuth();
  // Which of the two the machine is doing right now. Nobody logged in is the
  // premise of both; the setting decides whether that is a problem or an
  // opportunity.
  const { options: display } = useDisplayOptions();
  // Whether a tap can happen here at all: the bar reads tags, and this is the
  // screen the reader is plugged in beside. Both have to hold, and where they
  // do not this component is nothing at all -- it does not even listen, since
  // the reader's scans are broadcast to every screen that asks and a guest's
  // phone should not open a welcome card because somebody else tapped a glass
  // at the machine.
  const tappable =
    Boolean(display.nfc_enabled) && tapsHappenHere(session.device, session.control_paired);
  const mode = asking(mustLogin, session.authenticated, tappable);
  const required = mode === "now";
  const inviting = mode === "when-idle";
  // Two moments, two clips, and the bar decides both. Which one plays is not
  // known until the server has said what the tag meant, so these fire on the
  // answer rather than on the tap -- a glass that logs somebody in and a glass
  // that needs a name are different things to say.
  const welcomeBack = useSound(String(display.sound_glass_claimed ?? ""));
  const needsAName = useSound(String(display.sound_glass_unassigned ?? ""));
  const units = useUnits();
  //: One clock for every "is this still the same person?" question the
  //: machine asks, the guest logout included. The bar sets it once.
  const idleSeconds = Number(display.guest_idle_seconds ?? 0);
  const guestsMayAdd = Boolean(display.guests_may_add_glasses);
  // Which fields the bar has asked for. A name is never among them: without
  // one there is nobody to attribute a drink to.
  const askPhoto = Boolean(display.ask_for_photo);
  const askEmail = Boolean(display.ask_for_email);
  const askPin = Boolean(display.ask_for_pin);
  const askPhone = Boolean(display.ask_for_phone);
  // The two the blood-alcohol estimate needs. Grouped under one heading on
  // the form, because asked side by side and unexplained they read as a
  // machine being nosy rather than as a machine doing arithmetic.
  const askWeight = Boolean(display.ask_for_weight);
  const askSex = Boolean(display.ask_for_sex);

  const reset = useCallback(() => {
    setStage({ at: "waiting" });
    setName("");
    setOwnPin("");
    setEmail("");
    setPhone("");
    setWeight("");
    setSex("");
    setPhoto(null);
    setKind("vessel");
    setPin("");
  }, []);

  const close = useCallback(() => {
    setOpen(false);
    setWaved(true);
    reset();
  }, [reset]);

  // A tap always beats the dismissal: somebody holding a glass up to the
  // reader has answered the question the overlay was asking.
  const openFor = useCallback((next: Stage) => {
    setStage(next);
    setWaved(false);
    setOpen(true);
  }, []);

  const handleTap = useCallback(
    async (uid: string) => {
      setBusy(true);
      try {
        const result = await scanTag(uid);
        if (result.status === "claimed") {
          welcomeBack();
          openFor({ at: "hello", name: result.session.user });
          // Refreshed after the greeting has been up for a moment: re-reading
          // the session is what lets the overlay go, and doing it first would
          // replace "Hello, Sam" with a drinks list before anybody read it.
          setTimeout(() => {
            refresh();
            close();
          }, 1600);
        } else if (result.status === "person") {
          // A wristband whose wearer needed no proving: a guest is
          // authenticated without being authorised.
          welcomeBack();
          openFor({ at: "hello", name: result.session.user });
          setTimeout(() => {
            refresh();
            close();
          }, 1600);
        } else if (result.status === "bottle") {
          // Somebody at the menu has picked up a bottle rather than a glass.
          // Named rather than refused, so it reads as a wrong tag and not as a
          // machine that has stopped working.
          openFor({
            at: "bottle",
            what: result.vessel?.ingredient_name || result.vessel?.label || "",
          });
        } else if (result.status === "needs_pin") {
          openFor({ at: "pin", uid: result.nfc_uid, name: result.person?.name ?? "" });
        } else if (result.status === "unclaimed" && result.vessel) {
          needsAName();
          openFor({ at: "welcome", uid: result.nfc_uid, vessel: result.vessel });
        } else if (guestsMayAdd && (result.kinds?.length ?? 0) > 0) {
          // A tag nobody has entered is not a dead end: say who you are and it
          // becomes yours. Beats finding a member of staff mid-party.
          needsAName();
          setKind(result.kinds?.[0] ?? "vessel");
          openFor({
            at: "welcome",
            uid: result.nfc_uid,
            vessel: null,
            kinds: result.kinds ?? [],
          });
        } else {
          // Nothing to say. An unknown tag on a machine that will not take new
          // glasses is staff scanning inventory, or somebody's bus pass.

          openFor({ at: "unknown", uid: result.nfc_uid });
        }
      } catch (err) {
        toast.error((err as Error).message);
      } finally {
        setBusy(false);
      }
    },
    [close, guestsMayAdd, needsAName, openFor, refresh, welcomeBack]
  );

  useEffect(() => {
    if (!tappable) return;
    return watchScans(handleTap, "guest");
  }, [handleTap, tappable]);

  const enterPin = async (uid: string) => {
    setBusy(true);
    try {
      const result = await provePin(pin, uid);
      setStage({ at: "hello", name: result.session.user });
      setPin("");
      setTimeout(() => {
        refresh();
        close();
      }, 1600);
    } catch (err) {
      // Says which it was: the wrong PIN, or too many of them. Cleared either
      // way, because the next attempt is a fresh one.
      toast.error((err as Error).message);
      setPin("");
    } finally {
      setBusy(false);
    }
  };

  // The object URL is a reference into this document, so it is let go of
  // whichever way the dialog leaves rather than only when the photo is kept.
  const closeCrop = () => {
    if (crop) URL.revokeObjectURL(crop.src);
    setCrop(null);
  };

  const claim = async (uid: string) => {
    if (!name.trim()) return toast.error("We need a name to put on it");
    setBusy(true);
    try {
      // Only what was actually filled in. A blank field is somebody skipping
      // it, and sending "" would clear what a regular told the machine last
      // time they were here.
      const typedWeight = Number(weight);
      const result = await claimGlass({
        nfc_uid: uid,
        name: name.trim(),
        kind,
        ...(ownPin ? { pin: ownPin } : {}),
        ...(email.trim() ? { email: email.trim() } : {}),
        ...(phone.trim() ? { phone: phone.trim() } : {}),
        ...(typedWeight > 0 ? { weight_lb: units.fromWeight(typedWeight) } : {}),
        ...(sex ? { sex } : {}),
      });
      // After the claim, because the claim is what creates the guest and a
      // picture needs a row to belong to. A photo that will not upload is not
      // a reason to undo somebody's evening, so it only warns.
      if (photo) {
        try {
          await uploadMyPhoto(photo, taken ?? undefined);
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

  // Waving the overlay away is a decision by the person who did it, and it
  // stops meaning anything the moment the machine changes hands. Being asked
  // again is what `required` turning back on *is*: either somebody logged out
  // -- by hand, or by the idle clock, which is the common one -- or the bar
  // turned "log in to pour" on while nobody was. Either way the next person at
  // the machine should be asked who they are rather than inheriting a screen
  // that was cleared for somebody else.
  const asked = useRef(required);
  useEffect(() => {
    if (shouldAskAgain(asked.current, required)) {
      setWaved(false);
      reset();
    }
    asked.current = required;
  }, [required, reset]);

  // Back it comes, once whoever waved it away stops using the machine. Same
  // clock as the guest logout: both are asking whether this is still the same
  // person standing here.
  useIdle(required && waved, idleSeconds, () => {
    setWaved(false);
    reset();
  });

  // And on a machine that pours for anybody, the same quiet spell is the cue
  // to offer the question rather than to restore it. Held back while the
  // overlay is already up: it is an invitation, and repeating one at somebody
  // who is looking straight at it would only take the menu away again.
  useIdle(inviting && !open, idleSeconds, () => {
    openFor({ at: "waiting" });
  });

  // `tappable` again, because `open` wins outright inside shouldShow and a
  // screen with no reader beside it has no business being opened by one.
  const showing = tappable && shouldShow(open, required, waved);
  if (!showing) return null;

  return (
    <ModalShell label="Who is pouring">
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
          {/* Always, now that the machine can put this up by itself: an
                invitation nobody can decline is an obstruction, and this is
                also the only way back to the menu and to the button staff log
                in with. */}
          <Button variant="ghost" size="sm" className="mt-1" onClick={close}>
            Just looking
          </Button>
        </div>
      )}

      {stage.at === "unknown" && (
        <Card>
          <CardHeader>
            <CardTitle>That glass is not on the list</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm text-muted-foreground">
            <p>
              Nothing here carries the tag <code className="font-mono">{stage.uid}</code>. Somebody
              behind the bar can add it.
            </p>
            <Button variant="secondary" className="w-full" onClick={reset}>
              Try another glass
            </Button>
          </CardContent>
        </Card>
      )}

      {stage.at === "bottle" && (
        <Card>
          <CardHeader>
            <CardTitle>{stage.what ? `That is the ${stage.what}` : "That is a bottle"}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm text-muted-foreground">
            <p>Tap the glass you are drinking out of instead.</p>
            <Button variant="secondary" className="w-full" onClick={reset}>
              Try again
            </Button>
          </CardContent>
        </Card>
      )}

      {stage.at === "welcome" && (
        <Card>
          <CardHeader>
            <CardTitle>
              Welcome{stage.vessel?.label ? ` — glass ${stage.vessel.label}` : ""}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-5">
            {/* Only when the bar has both kinds on and the machine has never
                  seen this tag. With one kind there is nothing to ask, and
                  asking anyway is a question with one answer. */}
            {(stage.kinds?.length ?? 0) > 1 && (
              <div className="space-y-1">
                <span className="text-sm font-medium">What did you just tap?</span>
                <div className="grid grid-cols-2 gap-2">
                  {CLAIMABLE.map((choice) => (
                    <Button
                      key={choice.value}
                      type="button"
                      variant={kind === choice.value ? "default" : "secondary"}
                      onClick={() => setKind(choice.value)}
                    >
                      {choice.label}
                    </Button>
                  ))}
                </div>
              </div>
            )}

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
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = "";
                    if (file) setCrop({ src: URL.createObjectURL(file), name: file.name, file });
                  }}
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
                {photo && <span className="block text-xs text-muted-foreground">{photo.name}</span>}

                {/* A phone selfie is a tall rectangle and the avatar is a
                    circle. Placed here rather than left to the circle, because
                    the crop a circle takes on its own is the chin. */}
                {crop && (
                  <ImageCropper
                    src={crop.src}
                    name={crop.name}
                    round
                    title="Your photo"
                    onCancel={closeCrop}
                    onDone={(file) => {
                      setPhoto(file);
                      setTaken(crop.file);
                      closeCrop();
                    }}
                  />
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

            {askPhone && (
              <label className="block space-y-1">
                <span className="text-sm font-medium">Phone (optional)</span>
                <Input
                  type="tel"
                  autoComplete="tel"
                  value={phone}
                  placeholder="555 0100"
                  onChange={(e) => setPhone(e.target.value)}
                />
              </label>
            )}

            {(askWeight || askSex) && (
              <div className="space-y-2">
                <span className="text-sm font-medium">Optional</span>
                <p className="text-xs text-muted-foreground">
                  Only used to guess your blood alcohol later, which is for fun. Skip them and it
                  assumes an average build.
                </p>
                {askWeight && (
                  <Input
                    type="number"
                    inputMode="decimal"
                    min={0}
                    value={weight}
                    placeholder={`Weight in ${units.weightUnit}`}
                    onChange={(e) => setWeight(e.target.value)}
                  />
                )}
                {askSex && (
                  <div className="grid grid-cols-3 gap-2">
                    {SEXES.map((option) => (
                      <Button
                        key={option.value}
                        type="button"
                        variant={sex === option.value ? "default" : "secondary"}
                        onClick={() => setSex(option.value)}
                      >
                        {option.label}
                      </Button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {askPin && (
              <label className="block space-y-1">
                <span className="text-sm font-medium">PIN (optional)</span>
                <Input
                  type="password"
                  inputMode="numeric"
                  autoComplete="off"
                  value={ownPin}
                  onChange={(e) => setOwnPin(e.target.value)}
                />
                <span className="block text-xs text-muted-foreground">
                  Only if you want your drinks and your details kept to yourself. Pouring never asks
                  for it.
                </span>
              </label>
            )}

            <div className="flex gap-2">
              {/* Goes back to waiting rather than closing: they are holding
                    a glass the machine has just read, so the useful next step
                    is another tap, not an empty menu. */}
              <Button variant="secondary" className="flex-1" onClick={reset} disabled={busy}>
                Not me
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

      {/* A staff wristband. The band is the username and this is the
            password: a tag's number is readable by any phone that gets near
            it, so on its own it says who and proves nothing. Wrong PINs slow
            down on the server, per person. */}
      {stage.at === "pin" && (
        <Card>
          <CardHeader>
            <CardTitle>Hello, {stage.name}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-sm text-muted-foreground">Your PIN, and you are in.</p>
            <Input
              type="password"
              inputMode="numeric"
              autoComplete="off"
              autoFocus
              value={pin}
              aria-label="PIN"
              onChange={(e) => setPin(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && void enterPin(stage.uid)}
            />
            <div className="flex gap-2">
              <Button variant="secondary" className="flex-1" onClick={close} disabled={busy}>
                Not now
              </Button>
              <Button
                className="flex-1"
                disabled={busy || !pin}
                onClick={() => void enterPin(stage.uid)}
              >
                {busy ? "..." : "Log in"}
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
    </ModalShell>
  );
}
