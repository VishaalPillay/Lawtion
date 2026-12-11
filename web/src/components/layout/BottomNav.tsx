import { Link, useRouterState } from "@tanstack/react-router";
import { CalendarDays, FolderOpen, Mic } from "lucide-react";
import { cn } from "@/lib/utils";
import { useStage } from "./stage";

/** Width of a tab, the mic's slot and the gap between them: the indicator travels by these. */
const TAB = 64;
const MIC = 76;
const GAP = 6;

/** Which tab a screen belongs to. Tasks, the briefing and a hearing live inside Today. */
function activeTab(pathname: string): "today" | "cases" | null {
  if (pathname === "/" || pathname.startsWith("/tasks") || pathname.startsWith("/briefing")) {
    return "today";
  }
  if (pathname.startsWith("/cases")) return "cases";
  return null;
}

/**
 * Style 2 BottomNav on the black coat: a floating frosted pill, never full width. Today on
 * the left, the case files on the right, and between them the ember mic, raised out of the
 * pill on a ring of the ground so it reads as the one thing to press.
 *
 * On Today the glass mic already fills the screen, so this one stands by while the glass is
 * in view: it dims to a dark button with a small red recording light, and wakes back up to
 * ember once the docket covers the glass. It is a link to Capture in both states.
 */
export function BottomNav() {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const micInView = useStage((s) => s.micInView);
  const tab = activeTab(pathname);
  const standby = pathname === "/" && micInView;

  return (
    <nav
      aria-label="Main"
      className="pointer-events-none fixed inset-x-0 bottom-[calc(env(safe-area-inset-bottom)+18px)] z-30 flex justify-center px-6"
    >
      <div
        className="pointer-events-auto relative flex h-16 items-center rounded-full border border-pill-line bg-[rgb(22_22_24/0.74)] p-[7px] backdrop-blur-[18px]"
        style={{ gap: GAP }}
      >
        <span
          aria-hidden="true"
          className={cn(
            "absolute top-[7px] left-[7px] h-12 rounded-full bg-accent transition-[transform,opacity] duration-500 ease-spring",
            tab === null && "opacity-0",
          )}
          style={{
            width: TAB,
            transform: `translateX(${tab === "cases" ? TAB + MIC + GAP * 2 : 0}px)`,
          }}
        />

        <Link
          to="/"
          aria-label="Today"
          aria-current={tab === "today" ? "page" : undefined}
          className={cn(
            "relative flex h-12 items-center justify-center rounded-full transition-colors duration-300",
            tab === "today" ? "text-on-accent" : "text-ink",
          )}
          style={{ width: TAB }}
        >
          <CalendarDays className="size-[22px]" strokeWidth={2} aria-hidden="true" />
        </Link>

        {/* The mic's slot keeps its width; the button itself rises out of the pill. */}
        <span className="relative h-12" style={{ width: MIC }}>
          <Link
            to="/capture"
            aria-label="Record an update"
            className={cn(
              "absolute top-1/2 left-1/2 flex size-[76px] -translate-x-1/2 -translate-y-[58%] items-center justify-center rounded-full border-[6px] border-ground transition-[background-color,transform] duration-500 ease-spring active:scale-90",
              standby ? "bg-raised" : "bg-ember text-on-ember",
            )}
          >
            <span
              aria-hidden="true"
              className={cn(
                "pointer-events-none absolute -top-3 -left-2 size-12 rounded-full bg-glow-amber blur-[14px] transition-opacity duration-500",
                standby ? "opacity-0" : "opacity-60",
              )}
            />
            <span
              aria-hidden="true"
              className="absolute inset-0 overflow-hidden rounded-full border border-white/30"
            />
            <Mic
              aria-hidden="true"
              strokeWidth={2.2}
              className={cn(
                "relative size-7 transition-[transform,opacity] duration-500 ease-spring",
                standby ? "scale-50 opacity-0" : "scale-100 opacity-100",
              )}
            />
            {/* Standby: the red light on a recorder that is ready but not running. */}
            <span
              aria-hidden="true"
              className={cn(
                "absolute size-3 rounded-full bg-ember transition-[transform,opacity] duration-500 ease-spring",
                standby ? "scale-100 opacity-100" : "scale-0 opacity-0",
              )}
            />
            <span
              aria-hidden="true"
              className={cn(
                "absolute size-3 rounded-full bg-ember transition-opacity duration-500",
                standby ? "animate-ping-slow opacity-60" : "opacity-0",
              )}
            />
          </Link>
        </span>

        <Link
          to="/cases"
          aria-label="Cases"
          aria-current={tab === "cases" ? "page" : undefined}
          className={cn(
            "relative flex h-12 items-center justify-center rounded-full transition-colors duration-300",
            tab === "cases" ? "text-on-accent" : "text-ink",
          )}
          style={{ width: TAB }}
        >
          <FolderOpen className="size-[22px]" strokeWidth={2} aria-hidden="true" />
        </Link>
      </div>
    </nav>
  );
}
