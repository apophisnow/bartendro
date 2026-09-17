import {
  BarChart3,
  Database,
  Droplet,
  Mail,
  Nfc,
  Smartphone,
  Sparkles,
  Stethoscope,
  Tablet,
  Users,
  Wrench,
  Volume2,
  Wifi,
} from "lucide-react";
import type { DisplayOptions } from "@/types";

/**
 * The admin pages that belong to Settings rather than to the drink tabs, and
 * what the hub calls each of them.
 *
 * One list. There were two: this file held the paths, so the layout could ask
 * whether it was on a settings page without importing a component, and
 * SettingsPage held the same paths again with their names and their icons.
 * Nothing linked them, so a page added to one and not the other either went
 * missing from the hub or lost the back arrow above it -- silently, both ways.
 *
 * Here rather than in the page because the original reason still holds: the
 * layout must not import a module that exports components, or fast refresh
 * stops working. This one exports data, and icons are data.
 *
 * The titles are also what each page calls itself. See components/PageShell.
 */

export interface Section {
  to: string;
  icon: typeof Users;
  title: string;
  detail: string;
  /**
   * Whether this bar has the thing the page is about.
   *
   * A machine with the reader switched off has no use for a page that reads
   * tags, and offering one is offering a screen that cannot do anything. The
   * paths stay in SETTINGS_ROUTES either way: somebody who typed the address
   * or followed an old link still gets the page and the way back out of it.
   */
  needs?: (display: DisplayOptions) => boolean;
}

/**
 * The machine, as opposed to the drinks.
 *
 * Kept out of the top bar on purpose: this is set up once and then left alone,
 * while the drink tabs are worked in constantly during a party.
 */
export const SECTIONS: Section[] = [
  {
    // First, because it is the one people come back to: everything the bar
    // decides about whoever is standing in front of the machine. These were
    // seven cards down the Settings page, between the level sensors and the
    // restart button, with nothing saying they belonged together.
    to: "/admin/experience",
    icon: Sparkles,
    title: "UI and Guest Experience",
    detail: "What the machine is called, what it asks guests, and what it shows them.",
  },
  {
    to: "/admin/people",
    icon: Users,
    title: "People",
    detail: "Who can log in, and what each of them may do.",
  },
  {
    // Everything about tags, in the one place. The switches that say whether
    // the machine reads them and what a number may mean were a second page of
    // their own -- so a bar with wristbands to hand out had one screen for
    // deciding wristbands exist and another for the wristbands, and no link
    // between them. Never gated: this is where the reader is turned on, so a
    // machine with it off is exactly the machine that needs to reach it.
    to: "/admin/tags",
    icon: Nfc,
    title: "Tags",
    detail: "Whether the machine reads NFC, what a tag may mean, and every number in use.",
  },
  {
    to: "/admin/devices",
    icon: Tablet,
    title: "Screens",
    detail: "Which browsers are part of the bar, and whether that is asked for.",
  },
  {
    to: "/admin/sounds",
    icon: Volume2,
    title: "Sounds",
    detail: "What the machine says, and when. Upload your own, or turn a moment off.",
  },
  {
    to: "/admin/network",
    icon: Wifi,
    title: "Network",
    detail: "Run its own hotspot, or join your wifi.",
  },
  {
    to: "/admin/email",
    icon: Mail,
    title: "Email",
    detail: "A mail server, so the machine can say the gin has gone.",
  },
  {
    to: "/admin/levels",
    icon: Droplet,
    title: "Liquid levels",
    detail: "Calibrate the bottle sensors.",
  },
  {
    // Here rather than on the dispensers page, which is worked during a party.
    // A row of buttons across the top of that page put "empty every pump into
    // whatever is underneath" a thumb's width from "this bottle is full
    // again".
    to: "/admin/maintenance",
    icon: Wrench,
    title: "Maintenance",
    detail: "Flush the lines, reset the pumps, make the machine look again.",
  },
  {
    to: "/admin/backup",
    icon: Database,
    title: "Backup & restore",
    detail: "Download everything, or put a backup back.",
  },
  {
    to: "/admin/reports",
    icon: BarChart3,
    title: "Pours",
    detail: "What has been poured, and what it went through.",
  },
  {
    to: "/admin/debug",
    icon: Stethoscope,
    title: "Diagnostics",
    detail: "Logs and the machine's own account of itself.",
  },
];

/**
 * Reachable, but not in anybody's way.
 *
 * The glasses page reads tags with the phone that is looking at it, which is
 * what anybody entering glasses actually wants. This is the same reader
 * without the glasses list attached: useful for checking that a tag reads at
 * all, or for putting one on the stream while working on something else.
 */
export const ADVANCED: Section[] = [
  {
    to: "/admin/scan",
    icon: Smartphone,
    title: "Tag reader",
    detail: "Read tags with this phone and put them on the machine's scan stream.",
    needs: (display) => Boolean(display.nfc_enabled),
  },
];

/** The ones this bar has any use for. */
export function offered(sections: Section[], display: DisplayOptions): Section[] {
  return sections.filter((section) => !section.needs || section.needs(display));
}

/**
 * Every path under Settings, the hub itself included.
 *
 * Gating deliberately ignored. A page that is not offered is still a page, and
 * somebody who arrived at one by typing the address or following a link from
 * last month needs the step back up as much as anybody else does.
 */
export const SETTINGS_ROUTES = [
  "/admin/settings",
  ...SECTIONS.map((s) => s.to),
  ...ADVANCED.map((s) => s.to),
];

export function isSettingsRoute(pathname: string) {
  return SETTINGS_ROUTES.includes(pathname);
}
