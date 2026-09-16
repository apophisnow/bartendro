import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { claimSetup, finishSetup } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

/**
 * The first thing a new machine shows, and the only thing it shows.
 *
 * Bartendro used to ship with an administrator password printed in its own
 * source, which meant every machine ever built had the same one and nothing
 * ever made anybody change it. It now ships with none at all: the seeded
 * administrator has no password, nothing can log into it, and this is how it
 * gets one.
 *
 * The claim happens on arrival rather than on submit. Two people opening a new
 * machine on its own access point at the same moment is a race with an
 * administrator at the end of it, and the loser should find that out before
 * choosing a password rather than after.
 */
export default function SetupPage() {
  const { session, refresh } = useAuth();
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [busy, setBusy] = useState(false);
  const [mine, setMine] = useState(false);

  const claim = useCallback(
    () =>
      claimSetup().then(
        () => setMine(true),
        () => {
          // Somebody else got there first. `setup_taken` on the session is
          // what says so; there is nothing to tell this person but to wait.
          setMine(false);
          return refresh();
        }
      ),
    [refresh]
  );

  useEffect(() => {
    let listening = true;
    claimSetup().then(
      () => listening && setMine(true),
      () => {
        if (listening) void refresh();
      }
    );
    return () => {
      listening = false;
    };
  }, [refresh]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password !== again) return toast.error("Those two do not match");

    setBusy(true);
    try {
      await finishSetup(name.trim(), password);
      await refresh();
      toast.success("This machine is yours");
    } catch (err) {
      toast.error((err as Error).message);
      setBusy(false);
    }
  };

  if (!mine && session.setup_taken) {
    return (
      <div className="mx-auto max-w-md px-4 py-12">
        <Card>
          <CardHeader>
            <CardTitle>Somebody is setting this machine up</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm text-muted-foreground">
            <p>
              Another screen got here first. If that was not somebody you know, it is worth finding
              out who.
            </p>
            <Button variant="secondary" className="w-full" onClick={() => void claim()}>
              Try again
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <Card>
        <form onSubmit={submit}>
          <CardHeader>
            <CardTitle>Set up this machine</CardTitle>
          </CardHeader>
          <CardContent className="space-y-5">
            <p className="text-sm text-muted-foreground">
              It shipped without a password, so the first thing to do is choose one. This account
              runs the bar: recipes, hardware, settings and people.
            </p>

            <label className="block space-y-1">
              <span className="text-sm font-medium">What should we call you?</span>
              <Input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Sam"
                autoComplete="username"
                autoFocus
                required
              />
            </label>

            <label className="block space-y-1">
              <span className="text-sm font-medium">Password</span>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="new-password"
                required
              />
            </label>

            <label className="block space-y-1">
              <span className="text-sm font-medium">Once more</span>
              <Input
                type="password"
                value={again}
                onChange={(e) => setAgain(e.target.value)}
                autoComplete="new-password"
                required
              />
            </label>

            <Button type="submit" className="w-full" disabled={busy}>
              {busy ? "..." : "Set it up"}
            </Button>
          </CardContent>
        </form>
      </Card>
    </div>
  );
}
