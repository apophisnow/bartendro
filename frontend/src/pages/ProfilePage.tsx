import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { fetchMe, fetchMyPours, saveProfile, uploadMyPhoto } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import type { PourEntry, UserAccount } from "@/types";
import PourList from "@/components/PourList";
import Avatar from "@/components/Avatar";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Camera } from "lucide-react";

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
 */

export default function ProfilePage() {
  const [me, setMe] = useState<UserAccount | null>(null);
  const [drinks, setDrinks] = useState<PourEntry[] | null>(null);
  const [email, setEmail] = useState("");
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [busy, setBusy] = useState(false);
  const camera = useRef<HTMLInputElement>(null);
  const { refresh } = useAuth();
  const { options: display } = useDisplayOptions();
  // The data-collection settings govern what the machine asks a guest for,
  // wherever it asks. Staff and admins are exempt from the password one:
  // it is how they log in at all, so a bar that has stopped offering guests a
  // password must not also lock its own people out of changing theirs.
  const isGuest = me?.role === "guest";
  const maySetPassword = !isGuest || Boolean(display.ask_for_password);

  const load = useCallback(() => {
    fetchMe()
      .then((who) => {
        setMe(who);
        setEmail(who.email);
      })
      .catch((err) => toast.error((err as Error).message));
  }, []);

  useEffect(load, [load]);

  // Most of what being known by your glass buys you: seeing what you have had.
  // Failing quietly, because an account page that will not load because the
  // history did is a worse page than one with a gap in it.
  useEffect(() => {
    fetchMyPours(50)
      .then((history) => setDrinks(history.pours))
      .catch(() => setDrinks([]));
  }, []);

  const takePhoto = async (file: File) => {
    setBusy(true);
    try {
      await uploadMyPhoto(file);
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

  const saveEmail = async () => {
    setBusy(true);
    try {
      setMe(await saveProfile({ email }));
      toast.success(email.trim() ? "Address saved" : "Address removed");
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

  if (!me) {
    return (
      <div className="flex justify-center pt-12">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  return (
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
            if (file) takePhoto(file);
            e.target.value = "";
          }}
        />
        <Button
          variant="secondary"
          size="sm"
          disabled={busy}
          onClick={() => camera.current?.click()}
        >
          <Camera className="mr-2 h-4 w-4" />
          {me.photo ? "Retake photo" : "Take a photo"}
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Your drinks</CardTitle>
        </CardHeader>
        <CardContent>
          {drinks === null ? (
            <p className="py-4 text-center text-sm text-muted-foreground">Looking...</p>
          ) : (
            <PourList
              pours={drinks}
              empty="Nothing yet. Tap your glass at the machine and the next one is yours."
            />
          )}
        </CardContent>
      </Card>

      {(!isGuest || display.ask_for_email) && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Email</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <Input
              type="email"
              value={email}
              placeholder="sam@example.com"
              onChange={(e) => setEmail(e.target.value)}
            />
            <p className="text-xs text-muted-foreground">
              Optional. Nothing is sent to it — the bar asked for it, and that is all it is for.
            </p>
            <Button size="sm" disabled={busy || email === me.email} onClick={saveEmail}>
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
    </div>
  );
}
