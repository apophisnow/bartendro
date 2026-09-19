import { describe, it, expect } from "vitest";
import { sentenceFrom } from "./errors";

/** Exactly what werkzeug sends, which is what started all this. */
const werkzeug = (message: string) =>
  `<!doctype html>\n<html lang=en>\n<title>500 Internal Server Error</title>\n` +
  `<h1>Internal Server Error</h1>\n<p>${message}</p>\n`;

describe("the sentence in a refusal", () => {
  it("reads the message the machine sends", () => {
    expect(sentenceFrom('{"message":"Nothing on the machine holds that.","code":400}')).toBe(
      "Nothing on the machine holds that."
    );
  });

  it("takes the paragraph out of an error page, not the whole page", () => {
    // The bug, verbatim: stripping tags off the document glued the title and
    // the heading onto the front of the sentence.
    const shown = sentenceFrom(werkzeug("Bartendro is unable to pour drinks right now. Sorry."));
    expect(shown).toBe("Bartendro is unable to pour drinks right now. Sorry.");
    expect(shown).not.toContain("500");
    expect(shown).not.toContain("Internal Server Error");
  });

  it("decodes what was escaped to go in a page", () => {
    // The other half of the bug. An apostrophe reaching a toast as &#39; is
    // the tell that nobody translated it back.
    expect(sentenceFrom(werkzeug("&#39;quoted&#39;"))).toBe("'quoted'");
    expect(sentenceFrom('{"message":"Rum &amp; Coke &lt;br&gt; is not loaded"}')).toBe(
      "Rum & Coke <br> is not loaded"
    );
    expect(sentenceFrom(werkzeug("&quot;Old Fashioned&quot; &#x2014; no gin"))).toBe(
      '"Old Fashioned" — no gin'
    );
  });

  it("decodes the ampersand last", () => {
    // "&amp;lt;" is a literal "&lt;" that somebody escaped. Decoding the
    // ampersand first would turn it into a tag that was never there.
    expect(sentenceFrom('{"message":"&amp;lt;b&amp;gt;"}')).toBe("&lt;b&gt;");
  });

  it("falls back to whatever came back, rather than to nothing", () => {
    expect(sentenceFrom("Bad Gateway")).toBe("Bad Gateway");
    expect(sentenceFrom("<h1>nginx</h1>")).toBe("nginx");
  });

  it("has nothing to say about an empty body", () => {
    // The caller has a fallback for exactly this; an empty string is how it
    // gets asked for.
    expect(sentenceFrom("")).toBe("");
    expect(sentenceFrom("   ")).toBe("");
    expect(sentenceFrom(undefined as unknown as string)).toBe("");
  });

  it("is not fooled by JSON that has no message in it", () => {
    expect(sentenceFrom('{"code":500}')).toBe('{"code":500}');
    expect(sentenceFrom('{"message":""}')).toBe('{"message":""}');
  });
});
