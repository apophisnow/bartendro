import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Monitor, Tablet, Trash2 } from "lucide-react";
import { listDevices, makePairingCode, revokeDevice } from "@/api";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import { useAuth } from "@/context/AuthContext";
import type { Device, DeviceRole, PairingOffer } from "@/types";
import { SwitchRow, SaveStatus } from "@/components/OptionRows";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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

/**
 * Which screens are part of the bar.
 *
 * Every browser that can reach the machine looks alike to it, which was fine
 * while that meant "may read the menu" and wrong once it also meant "may pour"
 * and "may watch every tag the reader sees". The tablet on the counter runs
 * logged out all night, so being logged out was never something the machine
 * could refuse.
 *
 * Pairing only ever gates screens nobody is logged into. Staff and admins
 * reach what they always did from any browser at all -- which is also what
 * keeps a phone usable as a tag reader without pairing it first.
 */

const ROLES: { value: DeviceRole; label: string; detail: string }[] = [
  {
    value: "control",
    label: "Control",
    detail: "Pours, claims glasses, and receives tags from the reader.",
  },
  {
    value: "display",
    label: "Display",
    detail: "Shows the dashboard. Cannot pour and is not sent tags.",
  },
];

function seen(at: number) {
  if (!at) return "never";
  const days = Math.floor((Date.now() / 1000 - at) / 86400);
  if (days < 1) return "today";
  if (days === 1) return "yesterday";
  return `${days} days ago`;
}

export default function DevicesPage() {
  const { options, loading, saving, savedAt, commit } = useLiveOptions();
  const { refresh } = useAuth();
  const [devices, setDevices] = useState<Device[]>([]);
  const [name, setName] = useState("");
  const [role, setRole] = useState<DeviceRole>("control");
  const [offer, setOffer] = useState<PairingOffer | null>(null);
  const [losing, setLosing] = useState<Device | null>(null);

  // Shaped like PeoplePage's: a promise chain rather than an awaited call in
  // the effect body, which is what keeps the lint rule about setting state in
  // an effect satisfied.
  const load = useCallback(() => {
    listDevices()
      .then(setDevices)
      .catch((err) => toast.error((err as Error).message));
  }, []);

  useEffect(load, [load]);

  const offerCode = async () => {
    if (!name.trim()) return toast.error("Give the screen a name");
    try {
      setOffer(await makePairingCode(name.trim(), role));
      setName("");
      load();
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  const revoke = async (device: Device) => {
    try {
      await revokeDevice(device.id);
      setLosing(null);
      load();
      // This browser may have been the one revoked, in which case what it may
      // do has just changed under it.
      await refresh();
      toast.success(`${device.name || "That screen"} is no longer paired`);
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  if (loading || !options) {
    return (
      <div className="flex justify-center pt-12">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6 p-4">
      <h1 className="text-2xl font-bold">Screens</h1>

      <Card>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Only paired screens may pour"
            hint="Off, any browser that can reach the machine can pour and watch the tag reader, which is how it has always worked. On, a screen has to be introduced first — but staff and admins still reach everything from anywhere, so this cannot lock you out."
            checked={options.devices_must_be_paired}
            onChange={(v) => {
              void commit("devices_must_be_paired", v);
            }}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Pair a screen</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {offer ? (
            <div className="space-y-3 text-center">
              <p className="text-sm text-muted-foreground">
                Type this into {offer.name}. It works once, for ten minutes.
              </p>
              <p className="font-mono text-4xl font-bold tracking-widest">
                {offer.code.slice(0, 3)}-{offer.code.slice(3)}
              </p>
              <Button variant="secondary" className="w-full" onClick={() => setOffer(null)}>
                Done
              </Button>
            </div>
          ) : (
            <>
              <label className="block space-y-1">
                <span className="text-sm font-medium">What is it?</span>
                <Input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Bar tablet, telly in the corner"
                />
              </label>

              <div className="grid grid-cols-2 gap-2">
                {ROLES.map((choice) => (
                  <button
                    key={choice.value}
                    type="button"
                    onClick={() => setRole(choice.value)}
                    className={`rounded-md border p-3 text-left ${
                      role === choice.value ? "border-primary bg-primary/10" : "border-input"
                    }`}
                  >
                    <span className="block text-sm font-medium">{choice.label}</span>
                    <span className="block text-xs text-muted-foreground">{choice.detail}</span>
                  </button>
                ))}
              </div>

              <Button className="w-full" onClick={() => void offerCode()}>
                Make a code
              </Button>
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Paired</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {devices.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              None yet. Until one is paired, turning the switch above on would leave the machine
              unable to pour for anybody who is not logged in.
            </p>
          ) : (
            devices.map((device) => (
              <div key={device.id} className="flex items-center gap-3 rounded-md border p-3">
                {device.role === "display" ? (
                  <Monitor className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
                ) : (
                  <Tablet className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
                )}
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">
                    {device.name || "Unnamed"}
                    {device.is_this_one && (
                      <span className="text-muted-foreground"> — this screen</span>
                    )}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {device.role === "display" ? "Display" : "Control"}, seen{" "}
                    {seen(device.last_seen)}
                    {device.paired_by ? `, paired by ${device.paired_by}` : ""}
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Revoke ${device.name}`}
                  onClick={() => setLosing(device)}
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </div>
            ))
          )}
        </CardContent>
      </Card>

      <SaveStatus saving={saving} savedAt={savedAt} />

      <AlertDialog open={losing !== null} onOpenChange={(open) => !open && setLosing(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Revoke {losing?.name || "this screen"}?</AlertDialogTitle>
            <AlertDialogDescription>
              {losing?.is_this_one
                ? "This is the screen you are using. It will go back to reading the menu and nothing else."
                : "It goes back to reading the menu and nothing else. Pair it again with a new code."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={() => losing && void revoke(losing)}>
              Revoke
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
