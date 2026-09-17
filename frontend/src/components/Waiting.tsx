/**
 * A page with nothing to show yet.
 *
 * Almost every screen here opens by fetching something and has to put
 * *something* up while it waits. That is one decision, and it was made
 * twenty-three times: the same four class names copied into twenty-three
 * files, one of them a pixel-different size by accident rather than by intent,
 * and `main.tsx` already wrapping the identical markup as the router's lazy
 * fallback without anything else using it.
 *
 * Nothing about that is expensive. What it costs is that the spinner cannot be
 * changed -- a bar that wanted a slower one, or a word, or the machine's own
 * mark, would mean finding twenty-three of them and getting all twenty-three
 * right.
 *
 * `full` is the one real variant: a wall display waiting for its first board
 * has a whole screen to fill rather than a strip under a nav bar, so it centres
 * in the viewport instead of hanging below the top.
 */
export default function Waiting({ full = false }: { full?: boolean }) {
  return (
    <div
      className={
        full ? "flex min-h-[70vh] items-center justify-center" : "flex justify-center pt-12"
      }
    >
      <div
        className={`${full ? "h-10 w-10" : "h-8 w-8"} animate-spin rounded-full border-4 border-primary border-t-transparent`}
        // Announced rather than drawn silently: a screen reader is told the
        // page is working, and told once, instead of finding an empty region.
        role="status"
        aria-label="Loading"
      />
    </div>
  );
}
