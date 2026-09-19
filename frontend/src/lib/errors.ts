/**
 * Reading a refusal that was written for somebody else.
 *
 * A pure function over a string, so it lives here rather than in `api.ts`
 * and can be tested without a fetch or a DOM.
 */

/**
 * The one readable sentence in an error body, whatever shape it arrived in.
 *
 * Three shapes, in the order they are worth having. A JSON `message` is the
 * machine talking. An HTML error page has the sentence in its last paragraph
 * -- taking the paragraph rather than stripping tags off the whole document,
 * because a werkzeug page also carries a title and a heading, and flattening
 * all three ran them together into "500 Internal Server Error Internal Server
 * Error ...". Anything else is shown as it came.
 *
 * Entities are decoded last and on the way out, because the sentence was
 * escaped to be put in a page and is about to be put in a toast instead. An
 * apostrophe that survives as `&#39;` is the tell that nobody did this.
 */
export function sentenceFrom(body: string): string {
  const text = (body ?? "").trim();
  if (!text) return "";

  try {
    const parsed = JSON.parse(text) as { message?: unknown; description?: unknown };
    const said = parsed?.message ?? parsed?.description;
    if (typeof said === "string" && said.trim()) return decode(said.trim());
  } catch {
    // Not JSON. The other two shapes are below.
  }

  const paragraphs = [...text.matchAll(/<p[^>]*>([\s\S]*?)<\/p>/gi)];
  const last = paragraphs[paragraphs.length - 1]?.[1];
  if (last) return decode(last.replace(/<[^>]*>/g, "").trim());

  return decode(text.replace(/<[^>]*>/g, "").trim());
}

/** The five XML entities, plus numeric ones. Enough for an escaped sentence. */
function decode(text: string): string {
  return (
    text
      .replace(/&#(\d+);/g, (_, code: string) => String.fromCodePoint(Number(code)))
      .replace(/&#x([0-9a-f]+);/gi, (_, code: string) => String.fromCodePoint(parseInt(code, 16)))
      .replace(/&quot;/g, '"')
      .replace(/&apos;/g, "'")
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      // Ampersand last, or "&amp;lt;" decodes twice into a tag that was text.
      .replace(/&amp;/g, "&")
  );
}
