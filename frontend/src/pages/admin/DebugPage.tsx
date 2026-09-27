import { useState, useEffect } from "react";
import { toast } from "sonner";
import { RefreshCw } from "lucide-react";
import { fetchDebugInfo, restartServer } from "@/api";
import type { DebugInfo } from "@/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import PageShell from "@/components/PageShell";

/** "3 days, 4 hours" -- close enough for the question anyone is asking. */
function since(seconds: number): string {
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days) return `${days}d ${hours}h`;
  if (hours) return `${hours}h ${minutes}m`;
  return `${minutes}m`;
}

export default function DebugPage() {
  const [info, setInfo] = useState<DebugInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [restarting, setRestarting] = useState(false);

  useEffect(() => {
    let current = true;
    fetchDebugInfo()
      .then((d) => {
        if (current) setInfo(d);
      })
      .catch((err) => {
        if (current) toast.error((err as Error).message);
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [attempt]);

  // A button press is a fine place to set state; the effect above is not.
  const load = () => {
    setLoading(true);
    setAttempt((n) => n + 1);
  };

  return (
    <PageShell
      title="Diagnostics"
      width="wide"
      actions={
        <Button variant="outline" onClick={load} disabled={loading}>
          <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      }
    >
      {!info ? (
        <p className="pt-8 text-center text-muted-foreground">
          {loading ? "Asking the machine..." : "The machine did not answer."}
        </p>
      ) : (
        <>
          {info.startup_error && (
            <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
              <div className="font-medium">It did not start cleanly</div>
              <div className="pt-1 font-mono text-xs break-words">{info.startup_error}</div>
            </div>
          )}

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-base flex items-center justify-between">
                <span>Machine</span>
                <span className="flex gap-1.5">
                  <Badge variant={info.state === "error" ? "destructive" : "secondary"}>
                    {info.state}
                  </Badge>
                  {info.software_only && <Badge variant="outline">no hardware</Badge>}
                </span>
              </CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-3">
                <Fact label="Dispensers" value={String(info.dispensers)} />
                <Fact label="Drinks poured" value={String(info.counts.drinks_poured ?? "?")} />
                <Fact label="Shots poured" value={String(info.counts.shots_poured ?? "?")} />
                <Fact label="Version" value={info.version || "unknown"} />
                <Fact label="Host" value={info.system.hostname ?? "?"} />
                <Fact
                  label="Up"
                  value={info.system.uptime_seconds ? since(info.system.uptime_seconds) : "?"}
                />
                <Fact label="Load" value={info.system.load ? info.system.load.join("  ") : "?"} />
                <Fact
                  label="Disk free"
                  value={info.system.disk_free_mb ? `${info.system.disk_free_mb} MB` : "?"}
                />
                <Fact label="Python" value={info.system.python ?? "?"} />
              </dl>
              {info.system.platform && (
                <p className="pt-3 text-xs break-words text-muted-foreground">
                  {info.system.platform}
                </p>
              )}
            </CardContent>
          </Card>

          <LogCard
            title="Startup"
            hint="What the dispensers said when the machine came up."
            text={info.startup_log}
          />
          <LogCard title="Log" hint={info.log_path} text={info.log} tail />
        </>
      )}

      {/* Outside the branch above, because a machine that did not answer is
          the one most worth restarting. Three pages told people to "restart
          from Settings", and the only restart button there appeared when the
          simulate switch disagreed with the machine -- a reader plugged in
          after boot, or a pump board that stopped answering, had no way to
          ask for one. */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Restart the server</CardTitle>
          <p className="text-xs text-muted-foreground">
            Finds the pumps and the tag reader again. Anything pouring stops.
          </p>
        </CardHeader>
        <CardContent>
          <Button
            variant="secondary"
            disabled={restarting}
            onClick={async () => {
              setRestarting(true);
              try {
                await restartServer();
                toast.success("Restarting -- the screen will come back on its own");
              } catch (err) {
                toast.error((err as Error).message);
                setRestarting(false);
              }
            }}
          >
            {restarting ? "Restarting..." : "Restart now"}
          </Button>
        </CardContent>
      </Card>
    </PageShell>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="truncate tabular-nums">{value}</dd>
    </div>
  );
}

function LogCard({
  title,
  hint,
  text,
  tail,
}: {
  title: string;
  hint?: string;
  text: string;
  /** Scroll to the bottom, where the newest lines are. */
  tail?: boolean;
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-base">{title}</CardTitle>
        {hint && <p className="truncate font-mono text-xs text-muted-foreground">{hint}</p>}
      </CardHeader>
      <CardContent>
        {text?.trim() ? (
          <pre
            ref={(el) => {
              if (el && tail) el.scrollTop = el.scrollHeight;
            }}
            className="max-h-96 overflow-auto rounded-md bg-muted/60 p-3 font-mono text-xs whitespace-pre-wrap"
          >
            {text}
          </pre>
        ) : (
          <p className="py-2 text-sm text-muted-foreground">Nothing recorded.</p>
        )}
      </CardContent>
    </Card>
  );
}
