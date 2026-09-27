import {
  Cpu,
  Database,
  Droplet,
  Gauge,
  LayoutDashboard,
  Mail,
  MonitorSmartphone,
  Nfc,
  Server,
  Sparkles,
  Stethoscope,
  Users,
  Wrench,
  Volume2,
  Wifi,
} from "lucide-react";

/**
 * The admin area behind the Admin tab: which pages it has, what each is
 * called, and which menu each one is reached from.
 *
 * One list. There were two: this file held the paths, so the layout could ask
 * whether it was on a settings page without importing a component, and
 * SettingsPage held the same paths again with their names and their icons.
 * Nothing linked them, so a page added to one and not the other either went
 * missing from the hub or lost the back arrow above it -- silently, both ways.
 *
 * Here rather than in a page because the original reason still holds: the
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
}

export interface Group {
  /** Left off for a group that needs no heading, like the one at the top. */
  title?: string;
  sections: Section[];
}

/**
 * A page that is nothing but links.
 *
 * A page is a menu or it is settings, never both. The hub used to end in a
 * card of six machine settings and a switch that revealed one more link, so
 * "where is turbo mode" had no answer a heading could give -- it was under
 * whatever came last. Every setting now lives on the page about the thing it
 * changes, and a menu only says where those pages are.
 */
export interface Menu {
  to: string;
  title: string;
  groups: Group[];
}

/**
 * Pumps and how a pour is handled.
 *
 * The machine as a thing that moves liquid, as against the computer it runs
 * on -- that is System, below.
 */
export const HARDWARE: Menu = {
  to: "/admin/hardware",
  title: "Hardware",
  groups: [
    {
      sections: [
        {
          to: "/admin/pumps",
          icon: Gauge,
          title: "Pumps & pouring",
          detail: "What the machine found, and how fast and how much it pours.",
        },
        {
          to: "/admin/levels",
          icon: Droplet,
          title: "Liquid levels",
          detail: "Turn the bottle sensors on, and calibrate them.",
        },
        {
          // Here rather than on the dispensers page, which is worked during a
          // party. A row of buttons across the top of that page put "empty
          // every pump into whatever is underneath" a thumb's width from "this
          // bottle is full again".
          to: "/admin/maintenance",
          icon: Wrench,
          title: "Cleaning & Maintenance",
          detail: "Flush the lines, run a pump by hand, reset the pumps.",
        },
      ],
    },
  ],
};

/** The Pi the machine runs on, and what it keeps. */
export const SYSTEM: Menu = {
  to: "/admin/system",
  title: "System",
  groups: [
    {
      sections: [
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
          to: "/admin/backup",
          icon: Database,
          title: "Backup & restore",
          detail: "Download everything, or put a backup back.",
        },
        {
          to: "/admin/debug",
          icon: Stethoscope,
          title: "Diagnostics",
          detail: "Logs, the machine's own account of itself, and restarting it.",
        },
      ],
    },
  ],
};

/**
 * The hub, which is what the Admin tab opens.
 *
 * Kept out of the top bar on purpose: this is set up once and then left alone,
 * while the drink tabs are worked in constantly during a party.
 */
export const SETTINGS: Menu = {
  to: "/admin/settings",
  title: "Settings",
  groups: [
    {
      sections: [
        {
          // Here and not a tab. It is takings, and who has drunk how much --
          // nothing somebody working the bar needs mid-service, and the only
          // page staff could open that said what anybody spent. It replaced
          // the Pours report, which answered the same question with fewer
          // figures.
          to: "/admin/dashboard",
          icon: LayoutDashboard,
          title: "Dashboard",
          detail: "How tonight is going: what was poured, what it cost, and by whom.",
        },
      ],
    },
    {
      title: "Guests & staff",
      sections: [
        {
          // First, because it is the one people come back to: everything the
          // bar decides about whoever is standing in front of the machine.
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
          to: "/admin/devices",
          icon: MonitorSmartphone,
          title: "Devices",
          detail: "Which browsers are part of the bar, and whether that is asked for.",
        },
        {
          to: "/admin/sounds",
          icon: Volume2,
          title: "Sounds",
          detail: "What the machine says, and when. Upload your own, or turn a moment off.",
        },
        {
          // Everything about tags, in the one place: whether the machine reads
          // them, what one may mean, and every number in use. Never gated --
          // this is where the reader is turned on, so a machine with it off is
          // exactly the machine that needs to reach it.
          to: "/admin/tags",
          icon: Nfc,
          title: "Tags",
          detail: "Whether the machine reads NFC, what a tag may mean, and every number in use.",
        },
      ],
    },
    {
      title: "Machine",
      sections: [
        {
          to: HARDWARE.to,
          icon: Cpu,
          title: HARDWARE.title,
          detail: "The pumps, the level sensors, and cleaning.",
        },
        {
          to: SYSTEM.to,
          icon: Server,
          title: SYSTEM.title,
          detail: "Network, email, backups and diagnostics.",
        },
      ],
    },
  ],
};

const MENUS = [SETTINGS, HARDWARE, SYSTEM];

/**
 * Pages under Settings that no menu lists.
 *
 * The tag reader sat behind a "Show advanced tools" switch, which was a
 * setting whose only effect was one more link. It is on its way to being what
 * a phone paired as a scanner shows, and until then an old link still gets
 * the page and the way back out of it.
 */
const UNLISTED = ["/admin/scan"];

/**
 * The menu a page is reached from, for the step back up above it.
 *
 * Null for the hub itself, which has the tab, and for anything outside the
 * admin area's settings. An unlisted page goes back to the hub: it has no
 * other way out but the browser's.
 */
export function parentOf(pathname: string): Menu | null {
  for (const menu of MENUS) {
    if (menu.groups.some((g) => g.sections.some((s) => s.to === pathname))) return menu;
  }
  return UNLISTED.includes(pathname) ? SETTINGS : null;
}
