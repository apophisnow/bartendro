import type { ReactNode } from "react";

type Width = "narrow" | "wide" | "columns";

const WIDTHS: Record<Width, string> = {
  narrow: "max-w-lg",
  wide: "max-w-2xl",
  columns: "max-w-4xl",
};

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
  width = "narrow",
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
   * How much room the thing on the page actually needs.
   *
   * `narrow` is a column of settings, which reads better narrow. `wide` is a
   * list or a table, which does not. Those two were already roughly the split
   * -- it just had nothing saying so, which is how sibling settings pages
   * ended up different widths.
   *
   * `columns` is a working screen with more than one column of its own: the
   * dispensers page puts the pumps beside the shelf, and a bottle is dragged
   * from one to the other. At `wide` the two columns are 300px each and every
   * row of buttons in them wraps twice.
   *
   * Only a step past `wide`, not as far as the screen goes. It started at
   * `6xl` because a level bar took every pixel of slack it was given, so the
   * page was sized to a stretchy element rather than to anything anybody
   * needed to read. The bar has a width of its own now.
   *
   * One choice rather than a second boolean beside the first. Two flags and a
   * sentence about which wins is three states pretending to be four, and the
   * sentence is the part somebody gets wrong.
   */
  width?: Width;
  children: ReactNode;
}) {
  return (
    <div className={`mx-auto ${WIDTHS[width]} space-y-6 px-4 py-6`}>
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
