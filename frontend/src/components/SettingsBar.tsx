import { Link } from "react-router-dom";
import { ChevronLeft } from "lucide-react";

/**
 * The way back out of a settings sub-page.
 *
 * Settings is a tab of its own now, so the tabs stay up here and this is no
 * longer standing in for them -- it is one step back up, from Network or
 * Glasses to the list they came from. Shown only below /admin/settings, where
 * there would otherwise be nothing but the browser's back button.
 */
export default function SettingsBar() {
  return (
    <nav
      aria-label="Back to settings"
      // Two bars down: the top bar, then the admin tabs, then this.
      className="sticky top-[calc(var(--bar)*2)] z-10 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80"
    >
      <div className="flex h-[var(--bar)] items-center gap-1 px-2">
        <Link
          to="/admin/settings"
          className="inline-flex min-h-11 items-center gap-1 rounded-md px-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
        >
          <ChevronLeft className="h-4 w-4" />
          Settings
        </Link>
      </div>
    </nav>
  );
}
