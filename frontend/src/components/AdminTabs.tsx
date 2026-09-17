import { useEffect, useRef } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { cn } from "@/lib/utils";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import type { DisplayOptions } from "@/types";

interface Tab {
  to: string;
  label: string;
  /**
   * Whether this bar has the thing the tab is about.
   *
   * A tab for a feature the bar has switched off is a tab that leads to a
   * screen which cannot do anything -- and on a phone, where most of these
   * are already off to the right, it is one more thing to scroll past to
   * reach the ones that work. The routes stay: an old link still opens.
   */
  needs?: (display: DisplayOptions) => boolean;
}

/**
 * The screens worked during a party: what is loaded, what can be poured, how
 * it is offered.
 */
const TABS: Tab[] = [
  { to: "/admin/dashboard", label: "Dashboard" },
  { to: "/admin/dispensers", label: "Dispensers" },
  { to: "/admin/drinks", label: "Recipes" },
  { to: "/admin/ingredients", label: "Ingredients" },
  { to: "/admin/batch", label: "Batch" },
  { to: "/admin/menu", label: "Menu" },
  { to: "/admin/orders", label: "Orders" },
  // Bottles is stock, and stock is worked during a party: a jug is refilled,
  // a bottle is swapped for a different gin, somebody wants to know what the
  // vermouth cost. It was a section under Admin, which is admins only, so the
  // people actually carrying the bottles could not reach the page about them.
  // The endpoints behind it have always been staff's.
  { to: "/admin/containers", label: "Bottles" },
  // Glassware is worked during a party rather than set up before one -- a
  // glass comes back from the dishwasher, a tag stops reading, somebody puts
  // one down and walks off. It sat under Admin, which is admins only, so the
  // people actually handling the glasses could not reach the screen for them.
  // The endpoints behind it have always been staff's.
  //
  // Gone entirely on a bar whose glasses have no tags in them: the page is a
  // list of tags and a reader, and both are furniture without the setting.
  {
    to: "/admin/glasses",
    label: "Glassware",
    needs: (d) => Boolean(d.nfc_enabled && d.nfc_glasses),
  },
  // And bands are handed out, lost and cut off all evening, which is staff's
  // work rather than an administrator's. Only for a bar that bought them.
  {
    to: "/admin/wristbands",
    label: "Wristbands",
    needs: (d) => Boolean(d.nfc_enabled && d.nfc_wristbands),
  },
];

/**
 * Configuring the machine itself: network, people, sensors, backups.
 *
 * Here rather than hidden behind a menu, because it is one of the places you
 * go, and a bar cannot be set up from a hamburger nobody opens. Last, and
 * admins only -- staff work the bar, they do not re-plumb it, and the
 * endpoints behind every one of these refuse anybody else.
 */
const ADMIN_TAB = { to: "/admin/settings", label: "Admin" };

export default function AdminTabs() {
  const { pathname } = useLocation();
  const { isAdmin } = useAuth();
  const { options: display } = useDisplayOptions();
  const activeRef = useRef<HTMLAnchorElement | null>(null);
  const offered = TABS.filter((tab) => !tab.needs || tab.needs(display));
  const tabs = isAdmin ? [...offered, ADMIN_TAB] : offered;

  // On a phone or the robot's own screen most tabs are off to the right, so
  // bring the current one into view rather than leaving it hidden.
  useEffect(() => {
    activeRef.current?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [pathname]);

  return (
    <nav
      aria-label="Settings sections"
      // Sticky so the tabs stay reachable while scrolling a long page like
      // Recipes, which is where switching sections is most useful. Offset by
      // one bar, because the top bar is sticky too and they would otherwise
      // occupy the same line.
      className="sticky top-[var(--bar)] z-20 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80"
    >
      <div className="flex h-[var(--bar)] items-center gap-1 overflow-x-auto px-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {tabs.map((tab) => (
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
