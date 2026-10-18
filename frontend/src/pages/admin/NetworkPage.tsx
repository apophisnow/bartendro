import { useState, useEffect, useCallback } from "react";
import { toast } from "sonner";
import type { NetworkStatus, WifiNetwork, WifiMode } from "@/types";
import { fetchNetwork, scanNetworks, saveNetwork, fetchNetworkResult } from "@/api";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Wifi, RadioTower, Lock, RefreshCw, TriangleAlert } from "lucide-react";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";

/** Left blank, the password fields mean "keep what's stored". */
const KEEP_PASSWORD = "";

export default function NetworkPage() {
  const [status, setStatus] = useState<NetworkStatus | null>(null);
  const [loading, setLoading] = useState(true);

  const [mode, setMode] = useState<WifiMode>("ap");
  const [ssid, setSsid] = useState("");
  const [passwd, setPasswd] = useState(KEEP_PASSWORD);
  const [hidden, setHidden] = useState(false);
  const [apSsid, setApSsid] = useState("bartendro");
  const [apPasswd, setApPasswd] = useState(KEEP_PASSWORD);

  const [networks, setNetworks] = useState<WifiNetwork[]>([]);
  const [scanning, setScanning] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [switching, setSwitching] = useState(false);

  const applyStatus = useCallback((data: NetworkStatus) => {
    setStatus(data);
    setMode(data.configured_mode);
    setSsid(data.configured_ssid);
    setHidden(data.hidden);
    setApSsid(data.ap_ssid);
    // Passwords never come back from the server, so start both fields empty
    // and treat empty as "unchanged" on save.
    setPasswd(KEEP_PASSWORD);
    setApPasswd(KEEP_PASSWORD);
  }, []);

  useEffect(() => {
    fetchNetwork()
      .then(applyStatus)
      .catch((err) => toast.error((err as Error).message))
      .finally(() => setLoading(false));
  }, [applyStatus]);

  const handleScan = async () => {
    setScanning(true);
    try {
      setNetworks(await scanNetworks());
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setScanning(false);
    }
  };

  const handleApply = async () => {
    setConfirming(false);
    try {
      await saveNetwork({
        mode,
        ssid,
        // Undefined tells the server to keep the stored password.
        passwd: passwd === KEEP_PASSWORD ? undefined : passwd,
        hidden,
        ap_ssid: apSsid,
        ap_passwd: apPasswd === KEEP_PASSWORD ? undefined : apPasswd,
      });
      // From here the machine is moving to a different network and this page
      // will most likely stop being able to reach it. That is expected, so the
      // UI switches to explaining where to look rather than spinning.
      setSwitching(true);
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  const handleCheck = async () => {
    try {
      const result = await fetchNetworkResult();
      if (result.busy) {
        toast.info("Still switching...");
        return;
      }
      if (result.phase === "failed") {
        toast.error(result.error || "The switch failed");
      } else if (result.phase === "ok") {
        toast.success("Connected");
      }
      setSwitching(false);
      applyStatus(await fetchNetwork());
    } catch {
      toast.error("Still unreachable -- the machine may be on the other network now");
    }
  };

  if (loading) {
    return <Waiting />;
  }

  if (!status) return null;

  if (!status.available) {
    return (
      <PageShell title="Network">
        <Alert variant="destructive">
          <TriangleAlert />
          <AlertTitle>Wifi cannot be configured here</AlertTitle>
          <AlertDescription>{status.reason}</AlertDescription>
        </Alert>
      </PageShell>
    );
  }

  const joining = mode === "client";
  const lastFailed = status.last_result.phase === "failed";

  return (
    <PageShell title="Network">
      {lastFailed && (
        <Alert variant="destructive">
          <TriangleAlert />
          <AlertTitle>Last attempt failed</AlertTitle>
          <AlertDescription>
            {status.last_result.mode === "ap" ? (
              <>
                Could not start the hotspot &ldquo;{status.last_result.target}&rdquo;:{" "}
                {status.last_result.error}.
              </>
            ) : (
              <>
                Could not join &ldquo;{status.last_result.target}&rdquo;: {status.last_result.error}
                . The machine fell back to its own network.
              </>
            )}
          </AlertDescription>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Right now</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          <Row label="Mode">
            {status.mode === "ap" ? (
              <Badge variant="secondary">
                <RadioTower className="h-3 w-3" /> Own hotspot
              </Badge>
            ) : status.mode === "client" ? (
              <Badge variant="secondary">
                <Wifi className="h-3 w-3" /> Joined a network
              </Badge>
            ) : (
              <Badge variant="outline">Unknown</Badge>
            )}
          </Row>
          <Row label="Network">{status.ssid || "--"}</Row>
          <Row label="Address">{status.ip || "--"}</Row>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Mode</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <ModeOption
            selected={mode === "ap"}
            onSelect={() => setMode("ap")}
            icon={<RadioTower className="h-4 w-4" />}
            title="Run its own hotspot"
            detail={`Guests connect to "${apSsid}" and the machine is at ${status.ap_ip}. Works anywhere, needs no other equipment.`}
          />
          <ModeOption
            selected={joining}
            onSelect={() => setMode("client")}
            icon={<Wifi className="h-4 w-4" />}
            title="Join an existing network"
            detail="The machine sits on your wifi alongside everything else. Needs that network to be in range whenever it starts up."
          />
        </CardContent>
      </Card>

      {joining ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Network to join</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <Label htmlFor="ssid">Name (SSID)</Label>
                <Button variant="ghost" size="sm" onClick={handleScan} disabled={scanning}>
                  <RefreshCw className={scanning ? "h-3 w-3 animate-spin" : "h-3 w-3"} />
                  {scanning ? "Scanning" : "Scan"}
                </Button>
              </div>
              <Input
                id="ssid"
                value={ssid}
                onChange={(e) => setSsid(e.target.value)}
                placeholder="Your wifi network"
              />
              {networks.length > 0 && (
                <div className="bg-card rounded-md border divide-y max-h-56 overflow-y-auto">
                  {networks.map((n) => (
                    <button
                      key={n.ssid}
                      type="button"
                      onClick={() => setSsid(n.ssid)}
                      className="flex w-full items-center justify-between px-3 py-2 text-left text-sm hover:bg-accent"
                    >
                      <span className="truncate">{n.ssid}</span>
                      <span className="flex items-center gap-2 text-muted-foreground shrink-0">
                        {n.secure && <Lock className="h-3 w-3" />}
                        {n.signal}%
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="space-y-2">
              <Label htmlFor="passwd">Password</Label>
              <Input
                id="passwd"
                type="password"
                value={passwd}
                onChange={(e) => setPasswd(e.target.value)}
                placeholder={status.wifi_passwd_set ? "Unchanged" : "Network password"}
              />
              <p className="text-xs text-muted-foreground">
                Leave blank to keep the stored password, or for an open network.
              </p>
            </div>

            <Separator />
            <div className="flex items-center justify-between">
              <span className="text-sm">Hidden network</span>
              <Switch checked={hidden} onCheckedChange={setHidden} />
            </div>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Hotspot</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="ap-ssid">Name (SSID)</Label>
              <Input id="ap-ssid" value={apSsid} onChange={(e) => setApSsid(e.target.value)} />
            </div>
            <div className="space-y-2">
              <Label htmlFor="ap-passwd">Password</Label>
              <Input
                id="ap-passwd"
                type="password"
                value={apPasswd}
                onChange={(e) => setApPasswd(e.target.value)}
                placeholder={status.ap_secured ? "Unchanged" : "Open -- no password"}
              />
              <p className="text-xs text-muted-foreground">
                At least 8 characters, or blank for an open network anyone can join.
              </p>
            </div>
          </CardContent>
        </Card>
      )}

      {switching ? (
        <Alert>
          <TriangleAlert />
          <AlertTitle>Switching now</AlertTitle>
          <AlertDescription className="space-y-2">
            <p>
              {joining
                ? `The machine is joining "${ssid}". Reconnect this device to that network, then look for the machine there. If it cannot join, it puts its own hotspot back within a minute.`
                : `The machine is starting its hotspot "${apSsid}". Connect to that network and go to ${status.ap_ip}.`}
            </p>
            <Button variant="outline" size="sm" onClick={handleCheck}>
              Check result
            </Button>
          </AlertDescription>
        </Alert>
      ) : (
        <div className="flex justify-end">
          <Button
            onClick={() => setConfirming(true)}
            disabled={joining && !ssid.trim()}
            className="min-w-[120px]"
          >
            Apply
          </Button>
        </div>
      )}

      <AlertDialog open={confirming} onOpenChange={setConfirming}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {joining ? `Join "${ssid}"?` : `Start hotspot "${apSsid}"?`}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {joining
                ? `This device will lose contact with the machine. If the password is wrong, the machine puts its own hotspot back automatically, so you can always reach it at ${status.ap_ip} again.`
                : "The machine will stop using your wifi and run its own network instead. Anything connected to it now will be disconnected."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={handleApply}>
              {joining ? "Join" : "Start hotspot"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </PageShell>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <span className="text-muted-foreground">{label}</span>
      <span className="font-medium text-right truncate">{children}</span>
    </div>
  );
}

function ModeOption({
  selected,
  onSelect,
  icon,
  title,
  detail,
}: {
  selected: boolean;
  onSelect: () => void;
  icon: React.ReactNode;
  title: string;
  detail: string;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={
        "w-full rounded-lg border p-3 text-left transition-colors " +
        (selected ? "border-primary bg-accent" : "hover:bg-accent/50")
      }
    >
      <div className="flex items-center gap-2 font-medium text-sm">
        {icon}
        {title}
      </div>
      <p className="pt-1 text-xs text-muted-foreground">{detail}</p>
    </button>
  );
}
