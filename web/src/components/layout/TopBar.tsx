import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * The bar at the top of a long card screen (Edit words, close): it stays in reach while the
 * card scrolls under it. It takes over the page's own top padding (safe area + 20 px), so it
 * sits where the header always sat before any scroll and clears the notch once it sticks.
 * The page must keep `px-6` and `pt-[calc(env(safe-area-inset-top)+20px)]`.
 */
export function TopBar({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <header
      className={cn(
        "sticky top-0 z-20 -mx-6 -mt-[calc(env(safe-area-inset-top)+20px)] flex items-center justify-between bg-ground/85 px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-3 backdrop-blur-[18px]",
        className,
      )}
    >
      {children}
    </header>
  );
}
