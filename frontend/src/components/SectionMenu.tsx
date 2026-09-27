import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import PageShell from "@/components/PageShell";
import type { Menu, Section } from "@/lib/adminRoutes";

function SectionLink({ to, icon: Icon, title, detail }: Section) {
  return (
    <Link
      to={to}
      className="bg-card flex items-center gap-3 rounded-lg border p-3 transition-colors hover:bg-accent"
    >
      <Icon className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-medium">{title}</span>
        <span className="block text-xs text-muted-foreground">{detail}</span>
      </span>
      <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
    </Link>
  );
}

/**
 * A page of links: the Settings hub, and Hardware and System beneath it.
 *
 * One component for all three so that they cannot drift into three different
 * looks, and so that none of them grows a switch at the bottom -- there is
 * nowhere here to put one. See Menu in lib/adminRoutes.
 */
export default function SectionMenu({ menu }: { menu: Menu }) {
  return (
    <PageShell title={menu.title}>
      {menu.groups.map((group, i) => (
        <section key={group.title ?? i} className="space-y-2">
          {group.title && <h2 className="px-1 pt-2 text-sm font-semibold">{group.title}</h2>}
          {group.sections.map((section) => (
            <SectionLink key={section.to} {...section} />
          ))}
        </section>
      ))}
    </PageShell>
  );
}
