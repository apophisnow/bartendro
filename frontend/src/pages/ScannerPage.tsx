import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { postScan } from "@/api";
import { nfcSupport, explainNfcFailure, ignoreRepeats, readTags } from "@/lib/webnfc";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Nfc, ShieldAlert, Smartphone } from "lucide-react";
import PageShell from "@/components/PageShell";
import { useAuth } from "@/context/AuthContext";

/**
 * The phone you are holding, as a tag reader for staff.
 *
 * What a phone paired as a scanner opens onto, and reachable by staff from any
 * phone logged in. Carry it to the crate of glasses or the box of bands; the
 * page they are being entered on -- Glassware, Wristbands, a tablet across the
 * room -- answers each tap.
 *
 * It works because nothing downstream has to know where a tag came from
 * beyond one word. What is read here is posted to `/ws/scans`, the same hub
 * the wired reader publishes into, and the server marks it as staff's: so the
 * glassware page hears it and the welcome on the counter never does. That is
 * what makes a scanner safe to pair without a login -- it can offer any number
 * it likes, and none of them logs anybody in.
 *
 * Public, like the menu, because the phone it is for is logged into nothing.
 * The POST is what refuses a browser that is neither.
 */

interface Tap {
  uid: string;
  at: number;
  sent: boolean;
}

export default function ScannerPage() {
  const { isStaff, session } = useAuth();
  const [support] = useState(nfcSupport);
  const [reading, setReading] = useState(false);
  const [starting, setStarting] = useState(false);
  const [taps, setTaps] = useState<Tap[]>([]);
  const stop = useRef<(() => void) | null>(null);

  const send = useCallback((uid: string) => {
    setTaps((seen) => [{ uid, at: Date.now(), sent: false }, ...seen].slice(0, 25));
    postScan(uid)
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

  // Said up front rather than after the first tap is refused: somebody has
  // carried this phone to a crate of glasses, and the tap is the wrong moment
  // to find out it was never going to work.
  if (!isStaff && session.device !== "scanner") {
    return (
      <PageShell title="Tag reader">
        <Card>
          <CardContent className="space-y-2 pt-6 text-sm text-muted-foreground">
            <p>This phone is not one of the bar&rsquo;s scanners.</p>
            <p>
              Pair it as a scanner at Settings &rarr; Devices, or log in as staff, and it can read
              tags for the glassware and wristband pages.
            </p>
          </CardContent>
        </Card>
      </PageShell>
    );
  }

  if (support !== "ready") {
    return (
      <PageShell title="Tag reader">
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
      </PageShell>
    );
  }

  return (
    <PageShell title="Tag reader">
      <div className="flex flex-col items-center gap-4 text-center">
        <Nfc
          className={`h-20 w-20 ${reading ? "animate-pulse text-primary" : "text-muted-foreground"}`}
          aria-hidden
        />
        <p className="text-sm text-muted-foreground">
          {reading
            ? "Hold the back of the phone against the base of a glass."
            : "Every tag read here goes to the glassware and wristband pages."}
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
    </PageShell>
  );
}
