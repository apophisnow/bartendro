import { describe, it, expect, vi } from "vitest";
import { nfcSupport, explainNfcFailure, ignoreRepeats, readTags } from "./webnfc";
import type { NfcWindow } from "./webnfc";

describe("what the browser showing the page can do", () => {
  it("is ready in Chrome on Android over https", () => {
    expect(nfcSupport({ isSecureContext: true, NDEFReader: class {} as never })).toBe("ready");
  });

  it("blames http rather than the browser when the page is insecure", () => {
    // The whole reason the machine signs itself a certificate. Chrome hides
    // NDEFReader off a secure origin, so without checking this first the page
    // would tell somebody holding the right phone to go and find another one.
    expect(nfcSupport({ isSecureContext: false, NDEFReader: class {} as never })).toBe("insecure");
    expect(nfcSupport({ isSecureContext: false })).toBe("insecure");
  });

  it("blames the browser when the page is secure and there is no reader", () => {
    expect(nfcSupport({ isSecureContext: true })).toBe("unsupported");
  });
});

describe("explaining a refusal", () => {
  it("tells NFC being off apart from permission being refused", () => {
    expect(explainNfcFailure({ name: "NotReadableError" })).toMatch(/switched off/i);
    expect(explainNfcFailure({ name: "NotAllowedError" })).toMatch(/allow/i);
    expect(explainNfcFailure({ name: "NotSupportedError" })).toMatch(/no NFC reader/i);
  });

  it("falls back to whatever the error said", () => {
    expect(explainNfcFailure(new Error("the radio caught fire"))).toBe("the radio caught fire");
  });

  it("always has something to say", () => {
    expect(explainNfcFailure(undefined)).toBeTruthy();
    expect(explainNfcFailure({})).toBeTruthy();
  });
});

describe("a phone held against a glass", () => {
  it("taps once, however long it is held there", () => {
    const taps: string[] = [];
    let clock = 0;
    const tap = ignoreRepeats(
      (uid) => taps.push(uid),
      2000,
      () => clock
    );

    // Chrome reports continuously while the tag is in range.
    for (let i = 0; i < 20; i++) {
      tap("04A224B1");
      clock += 80;
    }
    expect(taps).toEqual(["04A224B1"]);
  });

  it("does not hold up the next glass", () => {
    const taps: string[] = [];
    let clock = 0;
    const tap = ignoreRepeats(
      (uid) => taps.push(uid),
      2000,
      () => clock
    );

    tap("04A224B1");
    clock += 50;
    tap("0FEE1234");
    expect(taps).toEqual(["04A224B1", "0FEE1234"]);
  });

  it("lets the same glass through again once it has been taken away", () => {
    const taps: string[] = [];
    let clock = 0;
    const tap = ignoreRepeats(
      (uid) => taps.push(uid),
      2000,
      () => clock
    );

    tap("04A224B1");
    clock += 2001;
    tap("04A224B1");
    expect(taps).toEqual(["04A224B1", "04A224B1"]);
  });
});

/** Chrome's NDEFReader, near enough to drive readTags with. */
function fakeReaderWindow() {
  const listeners = new Map<string, (event: Event) => void>();
  let signal: AbortSignal | undefined;

  class FakeReader {
    addEventListener(type: string, listener: (event: Event) => void) {
      listeners.set(type, listener);
    }
    async scan(options?: { signal?: AbortSignal }) {
      signal = options?.signal;
    }
  }

  return {
    win: { isSecureContext: true, NDEFReader: FakeReader } as unknown as NfcWindow,
    present: (serialNumber?: string) =>
      listeners.get("reading")?.({ serialNumber } as unknown as Event),
    failToRead: () => listeners.get("readingerror")?.(new Event("readingerror")),
    stopped: () => signal?.aborted ?? false,
  };
}

describe("reading tags", () => {
  it("reports the tag's own serial number", async () => {
    const reader = fakeReaderWindow();
    const onTag = vi.fn();
    await readTags({ onTag }, reader.win);

    reader.present("04:a2:24:b1");
    expect(onTag).toHaveBeenCalledWith("04:a2:24:b1");
  });

  it("says nothing about a tag it could not identify", () => {
    // A serial-less read names no glass, so there is no tap to report.
    const reader = fakeReaderWindow();
    const onTag = vi.fn();
    return readTags({ onTag }, reader.win).then(() => {
      reader.present(undefined);
      expect(onTag).not.toHaveBeenCalled();
    });
  });

  it("passes on a read that failed", async () => {
    const reader = fakeReaderWindow();
    const onTrouble = vi.fn();
    await readTags({ onTag: vi.fn(), onTrouble }, reader.win);

    reader.failToRead();
    expect(onTrouble).toHaveBeenCalledWith(expect.stringContaining("could not be read"));
  });

  it("hands back a way to stop", async () => {
    const reader = fakeReaderWindow();
    const stop = await readTags({ onTag: vi.fn() }, reader.win);

    expect(reader.stopped()).toBe(false);
    stop();
    expect(reader.stopped()).toBe(true);
  });

  it("refuses rather than throwing something unreadable in a browser with no NFC", async () => {
    await expect(readTags({ onTag: vi.fn() }, { isSecureContext: true })).rejects.toThrow(
      /cannot read NFC/i
    );
  });
});
