import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Card, CardHeader, CardTitle, CardContent, CardFooter } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

/**
 * The way in for somebody with a password, and for somebody who has not been
 * given one yet.
 *
 * The second half is new. An administrator can put a staff member on the rota
 * before they arrive, without inventing a password and reading it out across a
 * room -- which leaves an account with no way into it, and this is how the
 * person it belongs to closes that. They say who they are and choose their own
 * secrets, and the account stops being claimable from that moment.
 *
 * Deliberately one form with a switch rather than two pages: somebody standing
 * at a tablet being told "your account is ready" will look for the login, and
 * a second address is a second thing to tell them.
 */
export default function LoginPage() {
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [pin, setPin] = useState("");
  const [firstTime, setFirstTime] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const { login, claim, isAuthenticated } = useAuth();
  const navigate = useNavigate();

  if (isAuthenticated) {
    navigate("/admin/options", { replace: true });
    return null;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      // The machine says who you turned out to be. A guest gets no further
      // than the menu, so there is nowhere to send them but back to it.
      const who = firstTime ? await claim(user, password, pin) : await login(user, password);
      navigate(who.role === "guest" ? "/" : "/admin/options");
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex justify-center px-4 pt-12">
      <Card className="w-full max-w-sm">
        <form onSubmit={handleSubmit}>
          <CardHeader>
            <CardTitle>{firstTime ? "Set up your account" : "Admin Login"}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {firstTime && (
              <p className="text-muted-foreground text-sm">
                For an account somebody has made for you and not given a password to. Choose one now
                — after this it is an ordinary login.
              </p>
            )}
            <div className="space-y-2">
              <label htmlFor="user" className="text-sm font-medium">
                Username
              </label>
              <Input
                id="user"
                type="text"
                value={user}
                onChange={(e) => setUser(e.target.value)}
                autoComplete="username"
                required
              />
            </div>
            <div className="space-y-2">
              <label htmlFor="password" className="text-sm font-medium">
                {firstTime ? "Choose a password" : "Password"}
              </label>
              <Input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete={firstTime ? "new-password" : "current-password"}
                required
              />
            </div>
            {firstTime && (
              <div className="space-y-2">
                <label htmlFor="pin" className="text-sm font-medium">
                  A PIN, if you want one
                </label>
                <Input
                  id="pin"
                  type="password"
                  inputMode="numeric"
                  value={pin}
                  onChange={(e) => setPin(e.target.value)}
                  autoComplete="off"
                />
                {/* Optional, because a PIN is what makes a wristband a login
                    and somebody who has not been handed one has nothing to set
                    it for yet. Their own account page takes one later. */}
                <span className="text-muted-foreground block text-xs">
                  What you type after tapping a wristband. You can add one later instead.
                </span>
              </div>
            )}
          </CardContent>
          <CardFooter className="flex-col gap-3">
            <Button type="submit" className="w-full" disabled={submitting}>
              {submitting
                ? firstTime
                  ? "Setting up..."
                  : "Logging in..."
                : firstTime
                  ? "Set it up"
                  : "Login"}
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="w-full"
              onClick={() => {
                setFirstTime(!firstTime);
                setPassword("");
                setPin("");
              }}
            >
              {firstTime ? "I already have a password" : "First time here?"}
            </Button>
          </CardFooter>
        </form>
      </Card>
    </div>
  );
}
