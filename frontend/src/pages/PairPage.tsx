import { useState } from "react";
import { toast } from "sonner";
import { pairThisDevice } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

/**
 * What a screen the bar has not been introduced to offers instead of a pour.
 *
 * Reachable rather than forced: an unpaired screen can still read the menu, and
 * somebody behind the bar can still log in from it -- which is how they get to
 * the page that makes a code in the first place.
 */
export default function PairPage() {
  const { refresh } = useAuth();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await pairThisDevice(code);
      await refresh();
      toast.success("This screen is part of the bar");
      setCode("");
    } catch (err) {
      toast.error((err as Error).message);
      setCode("");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <Card>
        <form onSubmit={submit}>
          <CardHeader>
            <CardTitle>Pair this screen</CardTitle>
          </CardHeader>
          <CardContent className="space-y-5">
            <p className="text-sm text-muted-foreground">
              Somebody behind the bar can make a code at Settings → Screens. Until then this screen
              can read the menu, and that is all.
            </p>

            <label className="block space-y-1">
              <span className="text-sm font-medium">The code</span>
              <Input
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="ABC-DEF"
                autoComplete="off"
                autoCapitalize="characters"
                autoFocus
                className="text-center font-mono text-2xl tracking-widest"
              />
            </label>

            <Button type="submit" className="w-full" disabled={busy || !code.trim()}>
              {busy ? "..." : "Pair it"}
            </Button>
          </CardContent>
        </form>
      </Card>
    </div>
  );
}
