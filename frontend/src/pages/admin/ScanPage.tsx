import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { simulateScan } from "@/api";
import { nfcSupport, explainNfcFailure, ignoreRepeats, readTags } from "@/lib/webnfc";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Nfc, ShieldAlert, Smartphone } from "lucide-react";

/**
 * Turn the phone you are holding into the machine's tag reader.
 *
 * Meant to be opened on an Android phone rather than on the tablet at the bar,
 * and useful in two ways that turn out to be the same way. Entering a box of
 * new glasses means holding each one against something that can read it, and
 * walking the tablet round the room is not that. And a machine with no reader
 * plugged in -- a bench, a half-built one -- still needs its whole tap-to-pour
 * flow exercised.
 *
 * Both work because nothing downstream knows where a tag came from. What is
 * read here is posted to `/ws/scans`, the same hub the wired reader publishes
 * into, and comes back down the stream to every screen watching. So a tap here
 * raises the welcome screen on the bar tablet exactly as a real tap does: this
 * is the real path, not an imitation of it.
 */

interface Tap {
  uid: string;
  at: number;
  sent: boolean;
}

export default function ScanPage() {
  const [support] = useState(nfcSupport);
  const [reading, setReading] = useState(false);
  const [starting, setStarting] = useState(false);
  const [taps, setTaps] = useState<Tap[]>([]);
  const stop = useRef<(() => void) | null>(null);

  const send = useCallback((uid: string) => {
    setTaps((seen) => [{ uid, at: Date.now(), sent: false }, ...seen].slice(0, 25));
    simulateScan(uid)
      .then(() =>
        setTaps((seen) => seen.map((t) => (t.uid === uid && !t.sent ? { ...t, sent: true } : t)))
      )
      .catch((err) => toast.error((err as Error).message));
  }, []);

  const start = async () => {
    setStarting(true);
    try {
      // Debounced here rather than at the machine: a phone held against a
      // glass reports for as long as it is held there, and each of those
      // would otherwise pop the welcome screen at the bar all over again.
      stop.current = await readTags({
        onTag: ignoreRepeats(send),
        onTrouble: (message) => toast.error(message),
      });
      setReading(true);
    } catch (err) {
      toast.error(explainNfcFailure(err));
    } finally {
      setStarting(false);
    }
  };

  const halt = useCallback(() => {
    stop.current?.();
    stop.current = null;
    setReading(false);
  }, []);

  // Leaving the page puts the radio down. Chrome would otherwise keep reading
  // in the background, and taps would go on arriving at the bar from a phone
  // in somebody's pocket.
  useEffect(() => () => stop.current?.(), []);

  if (support !== "ready") {
    return (
      <div className="mx-auto max-w-lg space-y-4 px-4 py-6">
        <h2 className="text-center text-2xl font-bold">Scan with this phone</h2>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              {support === "insecure" ? (
                <ShieldAlert className="h-5 w-5 shrink-0" aria-hidden />
              ) : (
                <Smartphone className="h-5 w-5 shrink-0" aria-hidden />
              )}
              {support === "insecure" ? "This page is not on https" : "Not this browser"}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm text-muted-foreground">
            {support === "insecure" ? (
              <>
                <p>
                  Chrome only offers NFC to a page it loaded over https. The machine answers on
                  https at the same address -- try{" "}
                  <a
                    className="font-medium text-foreground underline"
                    href={`https://${window.location.host.replace(/:\d+$/, "")}${window.location.pathname}`}
                  >
                    this page over https
                  </a>
                  .
                </p>
                <p>
                  The first time, the phone will warn that the certificate is not trusted, because
                  the machine signed it itself. Install its authority once and the warning goes for
                  good:{" "}
                  <a
                    className="font-medium text-foreground underline"
                    href="/bartendro-ca.crt"
                    download
                  >
                    download bartendro-ca.crt
                  </a>
                  , then Settings &rarr; Security &rarr; Encryption &amp; credentials &rarr; Install
                  a certificate &rarr; CA certificate.
                </p>
              </>
            ) : (
              <>
                <p>
                  Reading a tag from the browser is Chrome on Android and nothing else -- not
                  Safari, not a desktop, not Firefox.
                </p>
                <p>
                  On the machine itself, the reader plugged into it does this job and needs no page
                  open at all.
                </p>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-lg space-y-6 px-4 py-6">
      <h2 className="text-center text-2xl font-bold">Scan with this phone</h2>

      <div className="flex flex-col items-center gap-4 text-center">
        <Nfc
          className={`h-20 w-20 ${reading ? "animate-pulse text-primary" : "text-muted-foreground"}`}
          aria-hidden
        />
        <p className="text-sm text-muted-foreground">
          {reading
            ? "Hold the back of the phone against the base of a glass."
            : "Every tag read here reaches the machine as though its own reader had read it."}
        </p>
        <Button
          size="lg"
          className="w-full"
          disabled={starting}
          variant={reading ? "secondary" : "default"}
          onClick={reading ? halt : start}
        >
          {starting ? "Starting..." : reading ? "Stop reading" : "Start reading"}
        </Button>
      </div>

      {taps.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Read just now</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1">
            {taps.map((tap) => (
              <div
                key={`${tap.uid}-${tap.at}`}
                className="flex items-baseline justify-between gap-3 border-b py-1.5 text-sm last:border-b-0"
              >
                <code className="font-mono">{tap.uid}</code>
                <span className="shrink-0 text-xs text-muted-foreground">
                  {tap.sent ? "sent" : "sending..."}
                </span>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
