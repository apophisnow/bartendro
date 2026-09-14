import { useEffect, useRef } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { cn } from "@/lib/utils";

/**
 * Drinks only.
 *
 * These are the screens worked during a party -- what is loaded, what can be
 * poured, how it is offered. Configuring the machine itself (network, login,
 * sensors, backups) is set up once and then left alone, so it lives under
 * Settings rather than taking up room here.
 */
const TABS = [
  { to: "/admin/dispensers", label: "Dispensers" },
  { to: "/admin/drinks", label: "Recipes" },
  { to: "/admin/ingredients", label: "Ingredients" },
  { to: "/admin/batch", label: "Batch" },
  { to: "/admin/menu", label: "Menu" },
];

export default function AdminTabs() {
  const { pathname } = useLocation();
  const activeRef = useRef<HTMLAnchorElement | null>(null);

  // On a phone or the robot's own screen most tabs are off to the right, so
  // bring the current one into view rather than leaving it hidden.
  useEffect(() => {
    activeRef.current?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [pathname]);

  return (
    <nav
      aria-label="Settings sections"
      // Sticky so the tabs stay reachable while scrolling a long page like
      // Recipes, which is where switching sections is most useful.
      className="sticky top-0 z-20 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80"
    >
      <div className="flex gap-1 overflow-x-auto px-2 py-1.5 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            ref={(node) => {
              if (pathname === tab.to) activeRef.current = node;
            }}
            className={({ isActive }) =>
              cn(
                // min-h-11 keeps every tab a comfortable touch target.
                "inline-flex min-h-11 shrink-0 items-center rounded-md px-3 text-sm font-medium transition-colors",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                isActive
                  ? "bg-secondary text-secondary-foreground"
                  : "text-muted-foreground hover:bg-accent hover:text-foreground"
              )
            }
          >
            {tab.label}
          </NavLink>
        ))}
      </div>
    </nav>
  );
}
