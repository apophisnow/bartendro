import type { ReactNode } from "react";

/**
 * The frame every admin screen sits in, and the heading at the top of it.
 *
 * Twenty screens each decided this for themselves and came out with five
 * different headings -- `h2` and `h1`, `text-2xl font-bold` and `text-xl
 * font-semibold`, centred and not, the same three class names in three
 * different orders -- and two container widths applied to sibling pages by no
 * rule anybody could state. None of it was a decision; it was whatever the
 * page before happened to have when somebody copied it.
 *
 * Left-aligned, because everything under it is: the tab bar, the cards, the
 * fields. A centred heading over left-aligned content was the odd one out on
 * whichever pages happened to have it.
 *
 * `h1`, because there is no other one. The shell has no heading of its own, so
 * every admin page was a document that began at level two.
 */
export default function PageShell({
  title,
  actions,
  wide = false,
  children,
}: {
  title: string;
  /**
   * A control that belongs to the whole page rather than to anything in it --
   * a refresh, a file picker. Beside the heading, because that is where those
   * four pages had already put theirs and it is the right place for them.
   */
  actions?: ReactNode;
  /**
   * Room for a list or a table rather than a column of settings.
   *
   * The one width distinction worth keeping: a page of switches reads better
   * narrow, and a page of rows does not. It was already roughly this split --
   * it just had nothing saying so, which is how sibling settings pages ended
   * up different widths.
   */
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={`mx-auto ${wide ? "max-w-2xl" : "max-w-lg"} space-y-6 px-4 py-6`}>
      {actions ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-2xl font-bold">{title}</h1>
          {actions}
        </div>
      ) : (
        <h1 className="text-2xl font-bold">{title}</h1>
      )}
      {children}
    </div>
  );
}
