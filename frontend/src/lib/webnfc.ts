/**
 * Reading a tag with the phone that is showing the page.
 *
 * The reader wired into the machine is how a glass is normally tapped. This is
 * the other way round -- the phone in a member of staff's hand becomes the
 * reader -- and nothing downstream can tell the difference: what the phone
 * reads is posted to `/ws/scans`, the same hub the wired reader publishes
 * into, and comes back down the stream to every screen watching.
 *
 * Web NFC is Chrome-on-Android only, and only offered to a secure context,
 * which is the whole reason the machine serves https at all. Caddy issues the
 * certificates from an authority it keeps on the machine; see
 * `scripts/Caddyfile`.
 */

/** What the browser showing this page can do about NFC. */
export type NfcSupport = "ready" | "insecure" | "unsupported";

/**
 * A tag held against the phone.
 *
 * `serialNumber` is the tag's own id -- the same thing the wired reader types
 * out -- and it arrives whether or not the tag carries any NDEF data, which is
 * what makes this work on blank tags glued into glasses.
 */
interface NdefReadingEvent extends Event {
  serialNumber?: string;
}

interface NdefReader {
  scan(options?: { signal?: AbortSignal }): Promise<void>;
  addEventListener(type: string, listener: (event: Event) => void): void;
}

/** Declared here rather than imported: it is in no TypeScript DOM library. */
export type NfcWindow = Partial<Window> & {
  NDEFReader?: new () => NdefReader;
};

export function nfcSupport(win: NfcWindow = window): NfcSupport {
  // Asked first because Chrome does not define NDEFReader at all off a secure
  // origin, so the two failures are indistinguishable from the name alone --
  // and their remedies could hardly be further apart. One is "use a different
  // browser"; the other is "you are on http, and there is an https address".
  if (!win.isSecureContext) return "insecure";
  return typeof win.NDEFReader === "function" ? "ready" : "unsupported";
}

/** Why the phone will not read, in words for whoever is holding it. */
export function explainNfcFailure(err: unknown): string {
  switch ((err as { name?: string })?.name) {
    case "NotAllowedError":
      return "Chrome would not allow it. It asks once per site -- reload and choose Allow.";
    case "NotSupportedError":
      return "This phone has no NFC reader.";
    case "NotReadableError":
      return "NFC is switched off. Turn it on in the phone's settings and try again.";
    case "AbortError":
      return "Stopped reading.";
    default:
      return (err as Error)?.message || "Could not start reading.";
  }
}

/**
 * Ignore the same tag read twice in quick succession.
 *
 * A phone held against a glass reports continuously for as long as it is held
 * there, and every one of those would otherwise be a separate tap on every
 * screen in the building. A second glass is a different tag and goes through
 * at once, so this costs nothing in the case that matters.
 */
export function ignoreRepeats(
  onTag: (uid: string) => void,
  withinMs = 2000,
  now: () => number = () => Date.now()
): (uid: string) => void {
  const seen = new Map<string, number>();
  return (uid) => {
    const at = now();
    const last = seen.get(uid);
    if (last !== undefined && at - last < withinMs) return;
    seen.set(uid, at);
    onTag(uid);
  };
}

export interface TagReaderHandlers {
  onTag: (uid: string) => void;
  /** Something was held against the phone and could not be read. */
  onTrouble?: (message: string) => void;
}

/**
 * Start reading, and hand back the way to stop.
 *
 * Must be called from something the person did -- Chrome will not start a scan
 * without a gesture behind it, which is why the page has a button rather than
 * simply reading whenever it is open.
 */
export async function readTags(
  handlers: TagReaderHandlers,
  win: NfcWindow = window
): Promise<() => void> {
  const Reader = win.NDEFReader;
  if (typeof Reader !== "function") {
    throw new Error("This browser cannot read NFC tags.");
  }

  const reader = new Reader();
  const stop = new AbortController();

  reader.addEventListener("reading", (event) => {
    const uid = (event as NdefReadingEvent).serialNumber;
    // A tag whose serial we cannot read is one we cannot tell apart from any
    // other, so there is nothing to report.
    if (uid) handlers.onTag(uid);
  });
  reader.addEventListener("readingerror", () => {
    handlers.onTrouble?.("Something was held against the phone but could not be read.");
  });

  await reader.scan({ signal: stop.signal });
  return () => stop.abort();
}
