import {
  BarChart3,
  Database,
  Droplet,
  Milk,
  Nfc,
  Smartphone,
  Stethoscope,
  Tablet,
  Users,
  Volume2,
  Wifi,
} from "lucide-react";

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

/**
 * The machine, as opposed to the drinks.
 *
 * Kept out of the top bar on purpose: this is set up once and then left alone,
 * while the drink tabs are worked in constantly during a party.
 */
export const SECTIONS = [
  {
    to: "/admin/people",
    icon: Users,
    title: "People",
    detail: "Who can log in, and what each of them may do.",
  },
  {
    to: "/admin/nfc",
    icon: Nfc,
    title: "What a tag can be",
    detail: "Whether the machine reads NFC, and whether a tag is a glass or a wristband.",
  },
  {
    to: "/admin/devices",
    icon: Tablet,
    title: "Screens",
    detail: "Which browsers are part of the bar, and whether that is asked for.",
  },
  {
    to: "/admin/tags",
    icon: Nfc,
    title: "Tags",
    detail: "Which numbers the bar answers to. Hand out a wristband, or retire one.",
  },
  {
    to: "/admin/containers",
    icon: Milk,
    title: "Bottles",
    detail: "The vessels that stand on the pumps, and what each one holds.",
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
    to: "/admin/levels",
    icon: Droplet,
    title: "Liquid levels",
    detail: "Calibrate the bottle sensors.",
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
export const ADVANCED = [
  {
    to: "/admin/scan",
    icon: Smartphone,
    title: "Tag reader",
    detail: "Read tags with this phone and put them on the machine's scan stream.",
  },
];

/** Every path under Settings, the hub itself included. */
export const SETTINGS_ROUTES = [
  "/admin/settings",
  ...SECTIONS.map((s) => s.to),
  ...ADVANCED.map((s) => s.to),
];

export function isSettingsRoute(pathname: string) {
  return SETTINGS_ROUTES.includes(pathname);
}
