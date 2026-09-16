import { useState } from "react";
import type { ReactNode } from "react";
import { toast } from "sonner";
import { Lock } from "lucide-react";
import { provePin } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

/**
 * What stands in front of somebody's own figures, for the few who asked it to.
 *
 * A guest's PIN is a step-up rather than a login. Tapping a glass logs them
 * straight in and their drinks are attributed exactly as before -- a keypad
 * between somebody and a drink would undo what a tag is for, and almost nobody
 * would set one. What it guards is the narrow part a found glass could
 * otherwise reach: their own blood-alcohol estimate and their own details.
 *
 * Renders its children untouched for everyone who set no PIN, which is almost
 * everyone. The server checks the same thing; this is so it rarely has to.
 */
export default function PinGate({ children }: { children: ReactNode }) {
  const { session, refresh } = useAuth();
  const [pin, setPin] = useState("");
  const [busy, setBusy] = useState(false);

  if (!session.has_pin || session.pin_verified) return <>{children}</>;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await provePin(pin);
      await refresh();
    } catch (err) {
      toast.error((err as Error).message);
      setPin("");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <form onSubmit={submit}>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <Lock className="h-4 w-4 shrink-0" aria-hidden />
            Your PIN
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">
            You set one, so this bit is yours rather than whoever is holding your glass.
          </p>
          <Input
            type="password"
            inputMode="numeric"
            autoComplete="off"
            aria-label="PIN"
            autoFocus
            value={pin}
            onChange={(e) => setPin(e.target.value)}
          />
          <Button type="submit" size="sm" disabled={busy || !pin}>
            {busy ? "..." : "That's me"}
          </Button>
        </CardContent>
      </form>
    </Card>
  );
}
