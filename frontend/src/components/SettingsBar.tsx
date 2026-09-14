import { Link, useLocation } from "react-router-dom";
import { ChevronLeft } from "lucide-react";

/**
 * Stands in for the drink tabs while inside Settings.
 *
 * Showing the drink tabs here would suggest Settings is one of them; showing
 * nothing would strand you on a sub-page with only the browser's back button.
 */
export default function SettingsBar() {
  const { pathname } = useLocation();
  const atRoot = pathname === "/admin/settings";

  return (
    <nav
      aria-label="Settings"
      className="sticky top-0 z-20 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80"
    >
      <div className="flex items-center gap-1 px-2 py-1.5">
        <Link
          to={atRoot ? "/admin/dispensers" : "/admin/settings"}
          className="inline-flex min-h-11 items-center gap-1 rounded-md px-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
        >
          <ChevronLeft className="h-4 w-4" />
          {atRoot ? "Drinks" : "Settings"}
        </Link>
      </div>
    </nav>
  );
}
