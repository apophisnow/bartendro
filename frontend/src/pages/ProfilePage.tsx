import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { fetchMe, originalImage, saveProfile, uploadMyPhoto } from "@/api";
import { useAuth } from "@/context/AuthContext";
import PinGate from "@/components/PinGate";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { SEXES } from "@/types";
import type { UserAccount } from "@/types";
import Avatar from "@/components/Avatar";
import ImageCropper from "@/components/ImageCropper";
import BacPanel from "@/components/BacPanel";
import { useUnits } from "@/hooks/useUnits";
import type { Sex } from "@/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Camera, Crop } from "lucide-react";
import Waiting from "@/components/Waiting";

/**
 * Your own account, as opposed to somebody else's.
 *
 * Most people who reach this arrived by tapping a glass: authenticated, with
 * no password and no face. The point of the page is that they can become
 * somebody the machine still recognises next week -- a photo, an address, and
 * a password that gets their name back when the glass is in the dishwasher.
 *
 * No name and no role here. The name is what every pour of theirs is filed
 * under and what staff log in with, and the role is the whole of the
 * authorisation model; both stay an administrator's job on the people page.
 *
 * And no list of what they have drunk. That was a card at the bottom of this
 * page and it has its own screen now: fifty rows on a good night, below the
 * settings, which made everything actually settable here sit above a scroll
 * nobody reaches. See MyDrinksPage.
 */

export default function ProfilePage() {
  const [me, setMe] = useState<UserAccount | null>(null);
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  // Held in whatever unit is being shown; converted once on save, because the
  // column is pounds and round-tripping a kilo figure through it on every
  // keystroke walks the number away from what was typed.
  const [weight, setWeight] = useState("");
  const [sex, setSex] = useState<Sex>("");
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [currentPin, setCurrentPin] = useState("");
  const [pin, setPin] = useState("");
  const [pinAgain, setPinAgain] = useState("");
  const [busy, setBusy] = useState(false);
  /**
   * The photo waiting to be positioned in its circle: one just taken, or the
   * one behind the saved circle, being framed again. `file` travels with the
   * crop so the machine can keep it, which is what makes the second case
   * possible at all.
   */
  const [crop, setCrop] = useState<{
    src: string;
    name: string;
    held: boolean;
    file?: File;
  } | null>(null);
  const camera = useRef<HTMLInputElement>(null);
  const { refresh } = useAuth();
  const { options: display } = useDisplayOptions();
  const units = useUnits();
  // The data-collection settings govern what the machine asks a guest for,
  // wherever it asks. Staff and admins are exempt from the password one:
  // it is how they log in at all, so a bar that has stopped offering guests a
  // password must not also lock its own people out of changing theirs.
  const isGuest = me?.role === "guest";
  // A password is how staff log in, so they keep the card. Guests have moved
  // to PINs: a password at a party is a thing nobody will do, and the job it
  // did for them is the one below.
  const maySetPassword = !isGuest;
  const maySetPin = !isGuest || Boolean(display.ask_for_pin);
  // A field the bar has switched off is not offered -- except to staff and
  // admins, who are not the people the data-collection settings are about.
  const asked = (on: boolean) => !isGuest || Boolean(on);
  const showEmail = asked(display.ask_for_email);
  const showPhone = asked(display.ask_for_phone);
  const showWeight = asked(display.ask_for_weight);
  const showSex = asked(display.ask_for_sex);
  // The estimate itself is a separate switch: a bar may want the number
  // without asking anybody anything, and it works on an assumed build.
  const showBac = Boolean(display.show_bac);

  const load = useCallback(() => {
    fetchMe()
      .then((who) => {
        setMe(who);
        setEmail(who.email);
        setPhone(who.phone);
        setSex(who.sex);
        setWeight(who.weight_lb ? String(units.toWeight(who.weight_lb)) : "");
      })
      .catch((err) => toast.error((err as Error).message));
    // The weight is put into the box in whichever unit the bar reads, so a
    // switch from pounds to kilos has to re-read it rather than leave 165
    // sitting under a "kg" label.
  }, [units]);

  useEffect(load, [load]);

  // The object URL is a reference into this document, so it is let go of
  // whichever way the dialog leaves rather than only when the photo is kept.
  // Only a photo just taken has one; a stored one is an ordinary address.
  const closeCrop = () => {
    if (crop?.held) URL.revokeObjectURL(crop.src);
    setCrop(null);
  };

  /**
   * Frame the photo already saved, starting from the one that was taken.
   *
   * Cropping is subtraction, so adjusting the stored circle could only ever
   * take more of the face away. Anything saved before originals were kept has
   * none, and is framed as it is.
   */
  const adjustPhoto = async () => {
    if (!me?.photo) return;
    setBusy(true);
    try {
      const original = await originalImage(me.photo).catch(() => "");
      setCrop({ src: original || me.photo, name: "photo", held: false });
    } finally {
      setBusy(false);
    }
  };

  const takePhoto = async (file: File) => {
    setBusy(true);
    try {
      await uploadMyPhoto(file, crop?.file);
      closeCrop();
      load();
      // The session carries the photo so the nav can show it; without this the
      // face in the corner stays whatever it was until the next page load.
      await refresh();
      toast.success("Photo saved");
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  /**
   * The wall in the room, on or off.
   *
   * Saved on the press rather than behind a Save button, unlike the fields
   * above it: those are things somebody is part-way through typing, and this
   * is a decision that is complete the moment it is made. Somebody turning
   * their name off a screen across the room should not then have to find a
   * button to confirm it -- least of all while it is still up there.
   */
  const saveWall = async (hide: boolean) => {
    setBusy(true);
    try {
      setMe(await saveProfile({ hide_on_wall: hide }));
      toast.success(hide ? "Your name is off the board" : "Your name is back on the board");
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const saveContact = async () => {
    setBusy(true);
    try {
      setMe(await saveProfile({ email, phone }));
      toast.success("Saved");
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  /**
   * The two the estimate needs.
   *
   * Sent together and only when deliberately saved, so the page is not
   * writing a half-typed weight on every keystroke. An empty field is 0,
   * which is how somebody takes the figure back out again.
   */
  const saveBody = async () => {
    setBusy(true);
    try {
      const typed = Number(weight);
      setMe(
        await saveProfile({
          weight_lb: typed > 0 ? units.fromWeight(typed) : 0,
          sex,
        })
      );
      toast.success("Saved");
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const savePassword = async () => {
    if (!password) return toast.error("Type a new password first");
    if (password !== again) return toast.error("Those two do not match");
    setBusy(true);
    try {
      setMe(
        await saveProfile({ password, ...(me?.has_password ? { current_password: current } : {}) })
      );
      setCurrent("");
      setPassword("");
      setAgain("");
      toast.success("Password set");
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const savePin = async () => {
    if (!pin) return toast.error("Type a new PIN first");
    if (pin !== pinAgain) return toast.error("Those two do not match");
    setBusy(true);
    try {
      setMe(await saveProfile({ pin, ...(me?.has_pin ? { current_pin: currentPin } : {}) }));
      setCurrentPin("");
      setPin("");
      setPinAgain("");
      // Setting it counts as proving it, so nothing asks again a moment later.
      await refresh();
      toast.success("PIN set");
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!me) {
    return <Waiting />;
  }

  return (
    <PinGate>
      <div className="mx-auto max-w-lg space-y-6 px-4 py-6">
        <div className="flex flex-col items-center gap-3 text-center">
          <Avatar name={me.name} photo={me.photo} size={96} />
          <div>
            <h2 className="text-2xl font-bold">{me.name}</h2>
            <p className="text-xs text-muted-foreground">
              {me.role === "guest" ? "Drinking here" : `Runs the bar — ${me.role}`}
            </p>
          </div>

          {/* A file input rather than getUserMedia: it opens the camera on a
            phone and the picker on a tablet, needs no permission dance, and
            works over plain http, which the bar tablet is on. */}
          <input
            ref={camera}
            type="file"
            accept="image/*"
            capture="user"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file)
                setCrop({ src: URL.createObjectURL(file), name: file.name, held: true, file });
              e.target.value = "";
            }}
          />
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={busy}
              onClick={() => camera.current?.click()}
            >
              <Camera className="mr-2 h-4 w-4" />
              {me.photo ? "Retake photo" : "Take a photo"}
            </Button>
            {/* Taking it again is a different thing from moving the one that
                was taken, and the circle is small enough that moving it is
                usually all anybody wanted. */}
            {me.photo && (
              <Button variant="ghost" size="sm" disabled={busy} onClick={() => void adjustPhoto()}>
                <Crop className="mr-2 h-4 w-4" />
                Adjust
              </Button>
            )}
          </div>

          {/* A phone selfie is a tall rectangle and the avatar is a circle, so
              something is always being thrown away. This is where somebody
              says what. */}
          {crop && (
            <ImageCropper
              src={crop.src}
              name={crop.name}
              round
              title="Your photo"
              onCancel={closeCrop}
              onDone={takePhoto}
            />
          )}
        </div>

        {showBac && <BacPanel />}

        {/* Not behind a display option, unlike the fields around it. Those
            are things the bar decides to ask for; this is the answer to a
            question the bar has already made public by putting a board on the
            wall, and it would be a strange setting to be able to switch off on
            somebody's behalf. */}
        <Card>
          <CardContent className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <p className="text-sm font-medium">Show my name on the board</p>
              <p className="pt-0.5 text-xs text-muted-foreground">
                The screen in the room says who poured what. Turn this off and your drinks still
                appear there, as somebody else&rsquo;s would — just without your name or your photo.
                Staff can still see whose they were.
              </p>
            </div>
            <Switch
              checked={!me.hide_on_wall}
              disabled={busy}
              aria-label="Show my name on the board"
              onCheckedChange={(on: boolean) => void saveWall(!on)}
            />
          </CardContent>
        </Card>

        {(showEmail || showPhone) && (
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">How to reach you</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {showEmail && (
                <Input
                  type="email"
                  autoComplete="email"
                  value={email}
                  placeholder="sam@example.com"
                  onChange={(e) => setEmail(e.target.value)}
                />
              )}
              {showPhone && (
                <Input
                  type="tel"
                  autoComplete="tel"
                  value={phone}
                  placeholder="555 0100"
                  onChange={(e) => setPhone(e.target.value)}
                />
              )}
              <p className="text-xs text-muted-foreground">Optional. Nothing is sent to either.</p>
              <Button
                size="sm"
                disabled={busy || (email === me.email && phone === me.phone)}
                onClick={saveContact}
              >
                Save
              </Button>
            </CardContent>
          </Card>
        )}

        {(showWeight || showSex) && (
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">For the estimate</CardTitle>
              <p className="text-xs text-muted-foreground">
                These two are used for one thing: working out the number above. Skip them and it
                assumes an average build instead, and says so.
              </p>
            </CardHeader>
            <CardContent className="space-y-3">
              {showWeight && (
                <label className="block space-y-1">
                  <span className="text-sm font-medium">Weight</span>
                  <div className="flex items-center gap-2">
                    <Input
                      type="number"
                      inputMode="decimal"
                      min={0}
                      value={weight}
                      placeholder={units.metric ? "64" : "140"}
                      aria-label={`Weight, in ${units.weightUnit}`}
                      onChange={(e) => setWeight(e.target.value)}
                    />
                    <span className="text-xs text-muted-foreground">{units.weightUnit}</span>
                  </div>
                </label>
              )}
              {showSex && (
                <fieldset className="space-y-1">
                  <legend className="text-sm font-medium">Sex</legend>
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
                  {/* Said plainly rather than left to be wondered about. The
                    field is here for one number and nothing else reads it. */}
                  <span className="block text-xs text-muted-foreground">
                    Alcohol spreads through body water, and the average fraction differs. That is
                    the whole of what this is for.
                  </span>
                </fieldset>
              )}
              <Button size="sm" disabled={busy} onClick={saveBody}>
                Save
              </Button>
            </CardContent>
          </Card>
        )}

        {maySetPassword && (
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">
                {me.has_password ? "Change password" : "Set a password"}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="text-xs text-muted-foreground">
                {me.has_password
                  ? "You need the one you have now: anybody holding your glass is already logged in as you."
                  : "So you get your name back without the glass — a different tumbler, a phone, or next week."}
              </p>
              {me.has_password && (
                <Input
                  type="password"
                  autoComplete="current-password"
                  value={current}
                  placeholder="Current password"
                  onChange={(e) => setCurrent(e.target.value)}
                />
              )}
              <Input
                type="password"
                autoComplete="new-password"
                value={password}
                placeholder="New password"
                onChange={(e) => setPassword(e.target.value)}
              />
              <Input
                type="password"
                autoComplete="new-password"
                value={again}
                placeholder="Once more"
                onChange={(e) => setAgain(e.target.value)}
              />
              <Button size="sm" disabled={busy || !password} onClick={savePassword}>
                {me.has_password ? "Change it" : "Set it"}
              </Button>
            </CardContent>
          </Card>
        )}

        {maySetPin && (
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">
                {me.has_pin ? "Change your PIN" : "Set a PIN"}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="text-xs text-muted-foreground">
                {me.has_pin
                  ? "You need the one you have now: anybody holding your glass is already logged in as you."
                  : "Keeps this page and your drinks to yourself. Pouring never asks for it, so it costs you nothing at the bar."}
              </p>
              {me.has_pin && (
                <Input
                  type="password"
                  inputMode="numeric"
                  autoComplete="off"
                  value={currentPin}
                  placeholder="Current PIN"
                  onChange={(e) => setCurrentPin(e.target.value)}
                />
              )}
              <Input
                type="password"
                inputMode="numeric"
                autoComplete="off"
                value={pin}
                placeholder="New PIN"
                onChange={(e) => setPin(e.target.value)}
              />
              <Input
                type="password"
                inputMode="numeric"
                autoComplete="off"
                value={pinAgain}
                placeholder="Once more"
                onChange={(e) => setPinAgain(e.target.value)}
              />
              <Button size="sm" disabled={busy || !pin} onClick={savePin}>
                {me.has_pin ? "Change it" : "Set it"}
              </Button>
            </CardContent>
          </Card>
        )}
      </div>
    </PinGate>
  );
}
