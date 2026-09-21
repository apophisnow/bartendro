import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Send } from "lucide-react";
import { fetchEmailSettings, saveEmailSettings, sendTestEmail } from "@/api";
import type { EmailSettings } from "@/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, FIELD_CLASS } from "@/components/ui/input";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";

/**
 * Where the machine sends mail from.
 *
 * A drinks robot has two things worth saying and no way to say either. One is
 * to whoever runs it -- the gin is nearly out, and nobody is standing there to
 * see the light. The other is to a guest who gave an address: what they had,
 * sent to them rather than shown on a tablet a whole party is queueing for.
 *
 * The machine cannot be a mail server itself. It sits behind a domestic
 * router, often on its own access point with no route out at all, and mail
 * from an address nobody can verify is mail nobody receives. So the bar
 * supplies a server -- their own, or whatever their provider gives them.
 *
 * **The test button is as much the point as the fields are.** Mail settings
 * are four values that are each individually plausible and wrong together, and
 * without a way to try them the failure shows up three weeks later as a bar
 * that never got the notice about the gin.
 */

const SECURITIES = [
  { value: "starttls", label: "STARTTLS", detail: "Port 587. What almost every provider wants." },
  { value: "ssl", label: "SSL/TLS", detail: "Port 465. The older implicit-TLS way." },
  { value: "none", label: "None", detail: "A relay on your own network that offers neither." },
] as const;

export default function EmailPage() {
  const [settings, setSettings] = useState<EmailSettings | null>(null);
  const [password, setPassword] = useState("");
  const [testing, setTesting] = useState(false);
  const [testTo, setTestTo] = useState("");

  const load = useCallback(() => {
    fetchEmailSettings()
      .then(setSettings)
      .catch((err) => toast.error((err as Error).message));
  }, []);

  useEffect(load, [load]);

  if (!settings) {
    return <Waiting />;
  }

  /**
   * Save one field as it is left.
   *
   * Field at a time, like every other settings screen here, so there is no
   * Save button to forget -- and the password is sent only when somebody has
   * actually typed one, because blank means untouched.
   */
  const put = async (patch: Partial<EmailSettings> & { password?: string }) => {
    try {
      setSettings(await saveEmailSettings(patch));
    } catch (err) {
      toast.error((err as Error).message);
      load();
    }
  };

  return (
    <PageShell title="Email" width="wide">
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">The server</CardTitle>
          <p className="text-muted-foreground text-xs">
            Your own mail server, or whatever your provider gives you. Leave the host blank and the
            machine sends nothing at all, which is how it shipped.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          <label className="block space-y-1">
            <span className="text-sm font-medium">Host</span>
            <Input
              defaultValue={settings.host}
              placeholder="smtp.example.com"
              onBlur={(e) => void put({ host: e.target.value })}
            />
          </label>

          <div className="flex gap-3">
            <label className="block w-28 space-y-1">
              <span className="text-sm font-medium">Port</span>
              <Input
                type="number"
                inputMode="numeric"
                defaultValue={settings.port}
                onBlur={(e) => void put({ port: Number(e.target.value) || 587 })}
              />
            </label>
            <label className="block flex-1 space-y-1">
              <span className="text-sm font-medium">Encryption</span>
              <select
                className={FIELD_CLASS}
                value={settings.security}
                onChange={(e) =>
                  void put({ security: e.target.value as EmailSettings["security"] })
                }
              >
                {SECURITIES.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p className="text-muted-foreground text-xs">
            {SECURITIES.find((s) => s.value === settings.security)?.detail}
          </p>

          <label className="block space-y-1">
            <span className="text-sm font-medium">Username</span>
            <Input
              defaultValue={settings.username}
              autoComplete="off"
              placeholder="usually the address"
              onBlur={(e) => void put({ username: e.target.value })}
            />
            <span className="text-muted-foreground block text-xs">
              Blank means no login at all, which is only sensible for a relay on your own network.
            </span>
          </label>

          <label className="block space-y-1">
            <span className="text-sm font-medium">Password</span>
            <Input
              type="password"
              autoComplete="new-password"
              value={password}
              placeholder={settings.password_set ? "unchanged" : "none"}
              onChange={(e) => setPassword(e.target.value)}
              onBlur={async (e) => {
                if (!e.target.value) return;
                await put({ password: e.target.value });
                setPassword("");
              }}
            />
            {/* Never read back, like the wifi password next door -- the box
                says whether one is set and the machine keeps the rest. */}
            <span className="text-muted-foreground block text-xs">
              {settings.password_set
                ? "One is set. Leave this blank to keep it."
                : "Kept on the machine and never sent back to this page."}
              {settings.password_set && (
                <Button
                  variant="link"
                  size="sm"
                  className="h-auto p-0 ps-2 text-xs"
                  onClick={() => void put({ clear_password: true } as never)}
                >
                  Remove it
                </Button>
              )}
            </span>
          </label>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Addresses</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <label className="block space-y-1">
            <span className="text-sm font-medium">Send as</span>
            <Input
              defaultValue={settings.sender}
              placeholder={settings.username || "bar@example.com"}
              onBlur={(e) => void put({ sender: e.target.value })}
            />
            <span className="text-muted-foreground block text-xs">
              Blank uses the username. Most providers will only accept an address they know is
              yours.
            </span>
          </label>

          <label className="block space-y-1">
            <span className="text-sm font-medium">Send notices to</span>
            <Input
              defaultValue={settings.notify}
              placeholder="nobody"
              onBlur={(e) => void put({ notify: e.target.value })}
            />
            <span className="text-muted-foreground block text-xs">
              Where the machine says a bottle has gone low or empty — the thing nobody sees, because
              nobody is standing there. Blank means it keeps that to itself.
            </span>
          </label>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Try it</CardTitle>
          <p className="text-muted-foreground text-xs">
            Four settings that are each plausible on their own and wrong together is the ordinary
            way this goes. Better to find out now than three weeks from now.
          </p>
        </CardHeader>
        <CardContent className="space-y-3">
          <Input
            value={testTo}
            placeholder={settings.notify || "somebody@example.com"}
            onChange={(e) => setTestTo(e.target.value)}
          />
          <Button
            className="w-full"
            disabled={testing || !settings.configured}
            onClick={async () => {
              setTesting(true);
              try {
                const said = await sendTestEmail(testTo || settings.notify);
                if (said.ok) toast.success(said.message);
                else toast.error(said.message);
              } catch (err) {
                toast.error((err as Error).message);
              } finally {
                setTesting(false);
              }
            }}
          >
            <Send className="mr-2 h-4 w-4" />
            {testing ? "Sending..." : "Send a test message"}
          </Button>
          {!settings.configured && (
            <p className="text-muted-foreground text-xs">
              Nothing to try yet — the machine needs a host before it can send anything.
            </p>
          )}
        </CardContent>
      </Card>
    </PageShell>
  );
}
