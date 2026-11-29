import { Link } from "@tanstack/react-router";
import { CalendarDays, FolderOpen, ListChecks, Mic } from "lucide-react";
import type { ComponentType } from "react";

type Tab = {
  to: "/" | "/cases" | "/tasks";
  label: string;
  icon: ComponentType<{ className?: string }>;
};

const TABS: Tab[] = [
  { to: "/", label: "Today", icon: CalendarDays },
  { to: "/cases", label: "Cases", icon: FolderOpen },
  { to: "/tasks", label: "Tasks", icon: ListChecks },
];

/**
 * Style 2 BottomNav, Calm: a floating ink pill (never full width, no top border) with
 * icon-only tabs; the current tab is a ground-coloured pill. The record button floats beside
 * it as a small glowing capsule, the one warm thing on screen, always under the thumb.
 */
export function BottomNav() {
  return (
    <nav
      aria-label="Main"
      className="pointer-events-none fixed inset-x-0 bottom-[calc(env(safe-area-inset-bottom)+20px)] z-10 flex items-center justify-center gap-3 px-6"
    >
      <div className="pointer-events-auto flex h-16 items-center gap-1 rounded-full bg-ink p-2">
        {TABS.map(({ to, label, icon: Icon }) => (
          <Link
            key={to}
            to={to}
            aria-label={label}
            className="flex h-12 w-16 items-center justify-center rounded-full text-ground transition-colors duration-300"
            activeProps={{ className: "bg-ground text-ink", "aria-current": "page" }}
            activeOptions={{ exact: to === "/" }}
          >
            <Icon className="size-[22px]" />
          </Link>
        ))}
      </div>
      <Link
        to="/capture"
        aria-label="Record a hearing update"
        className="pointer-events-auto relative flex size-16 items-center justify-center overflow-hidden rounded-full bg-capsule text-on-capsule transition-transform duration-300 ease-spring active:scale-96"
      >
        <span
          aria-hidden="true"
          className="absolute -top-3 -left-2 size-12 rounded-full bg-glow-amber opacity-80 blur-[14px]"
        />
        <span
          aria-hidden="true"
          className="absolute -right-3 -bottom-4 size-12 rounded-full bg-glow-warm blur-[14px]"
        />
        <span aria-hidden="true" className="absolute inset-0 rounded-full border border-white/45" />
        <Mic aria-hidden="true" className="relative size-7" />
      </Link>
    </nav>
  );
}
