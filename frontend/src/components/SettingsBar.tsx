import { Link } from "react-router-dom";
import { ChevronLeft } from "lucide-react";

/**
 * The way back out of a settings sub-page.
 *
 * Settings is a tab of its own now, so the tabs stay up here and this is no
 * longer standing in for them -- it is one step back up, to the menu the page
 * was reached from: Network to System, System to Settings. Every page used to
 * go straight back to the hub, which was right while the hub was the only
 * menu there was.
 */
export default function SettingsBar({ to, title }: { to: string; title: string }) {
  return (
    <nav
      aria-label={`Back to ${title}`}
      // Two bars down: the top bar, then the admin tabs, then this.
      className="sticky top-[calc(var(--bar)*2)] z-10 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80"
    >
      <div className="flex h-[var(--bar)] items-center gap-1 px-2">
        <Link
          to={to}
          className="inline-flex min-h-11 items-center gap-1 rounded-md px-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
        >
          <ChevronLeft className="h-4 w-4" />
          {title}
        </Link>
      </div>
    </nav>
  );
}
