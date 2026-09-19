import type { ReactNode } from "react";
import { useScrollLock } from "@/hooks/useScrollLock";
import { cn } from "@/lib/utils";

/**
 * The scrim every full-screen modal sits on, and the one place that decides
 * what happens when the card is taller than the screen.
 *
 * Four modals had the same class string copied into them, which was fine until
 * one of them grew. The welcome card does: with the kind chooser, a photo, an
 * email, a phone, a weight, a sex and a PIN all switched on it is taller than a
 * tablet held in landscape. Centred inside a `fixed` box that is exactly the
 * viewport, a card that does not fit overflows *both* ends equally -- the title
 * above the top edge, "That's me" below the bottom one -- and neither is
 * reachable, because `fixed` does not scroll with the document and the document
 * is locked besides.
 *
 * So the scrim scrolls, rather than the page behind it. `min-h-full` on the
 * inner box is what keeps both cases right from one rule: a short card centres
 * in a box exactly the height of the screen, and a tall one grows the box past
 * it and starts at the top, where it is read from anyway. The padding is on
 * that inner box and not on the scroll container, so it survives at the bottom
 * of the scroll rather than being swallowed by it.
 *
 * `overscroll-contain` because a finger that reaches the end of the card should
 * stop there. The page underneath is locked, but iOS honours that lock about as
 * far as it feels like, and scroll chaining is how it gets out.
 *
 * The lock lives here rather than in each modal because two of the four had
 * quietly never taken one: a drink refused for being too big, or for being one
 * too many, left the menu sliding about behind the card that was explaining
 * why. Rendering this component is what makes something a modal, so it is the
 * one place that cannot forget.
 */
export default function ModalShell({
  label,
  className,
  children,
}: {
  /** What the modal is, for somebody who cannot see it. */
  label: string;
  /** The scrim itself, for a modal that wants a darker one. */
  className?: string;
  children: ReactNode;
}) {
  useScrollLock(true);

  return (
    <div
      className={cn(
        "fixed inset-0 z-50 overflow-y-auto overscroll-contain bg-background/70 backdrop-blur-md",
        className
      )}
      role="dialog"
      aria-modal="true"
      aria-label={label}
    >
      <div className="flex min-h-full items-center justify-center p-4">
        <div className="w-full max-w-sm">{children}</div>
      </div>
    </div>
  );
}
