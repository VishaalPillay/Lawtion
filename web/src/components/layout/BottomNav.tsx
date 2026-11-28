import { Link } from "@tanstack/react-router";
import { CalendarDays, CheckSquare, FolderOpen, Mic, Settings } from "lucide-react";
import type { ComponentType } from "react";

type Item = { to: string; label: string; icon: ComponentType<{ className?: string }> };

const left: Item[] = [
  { to: "/", label: "Today", icon: CalendarDays },
  { to: "/cases", label: "Cases", icon: FolderOpen },
];
const right: Item[] = [
  { to: "/tasks", label: "Tasks", icon: CheckSquare },
  { to: "/settings", label: "Settings", icon: Settings },
];

function NavItem({ to, label, icon: Icon }: Item) {
  return (
    <Link
      to={to}
      className="flex min-h-12 flex-1 flex-col items-center justify-center gap-0.5 text-xs text-navy-500"
      activeProps={{ className: "text-navy-900 font-semibold" }}
      activeOptions={{ exact: to === "/" }}
    >
      <Icon className="size-6" />
      {label}
    </Link>
  );
}

/** One-thumb bottom navigation with the mic always reachable in the centre. */
export function BottomNav() {
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-10 border-t border-cream-200 bg-cream-50/95 pb-[env(safe-area-inset-bottom)] backdrop-blur"
    >
      <div className="mx-auto flex h-16 max-w-md items-center px-2">
        {left.map((i) => (
          <NavItem key={i.to} {...i} />
        ))}
        <div className="flex flex-1 justify-center">
          <Link
            to="/capture"
            aria-label="Record hearing update"
            className="-mt-8 flex size-16 items-center justify-center rounded-full bg-navy-900 text-gold-500 shadow-lg ring-4 ring-cream-50 active:scale-95"
          >
            <Mic className="size-8" />
          </Link>
        </div>
        {right.map((i) => (
          <NavItem key={i.to} {...i} />
        ))}
      </div>
    </nav>
  );
}
