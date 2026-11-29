import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * A violet rubber stamp: outcomes (ADJOURNED, HEARD), days (TODAY) and verdicts on a task
 * (SUSTAINED). Always words, tilted like it was thumped on by hand.
 */
export function Stamp({
  children,
  tilt = -8,
  size = "md",
  className,
}: {
  children: ReactNode;
  tilt?: number;
  size?: "sm" | "md" | "lg";
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-block shrink-0 rounded-[6px] border-stamp leading-tight font-bold tracking-[0.14em] whitespace-nowrap text-stamp uppercase",
        size === "sm" && "border-2 px-1.5 text-[11px]",
        size === "md" && "border-[2.5px] px-2 py-px text-[12px]",
        size === "lg" && "border-[3px] px-2.5 py-0.5 text-[15px]",
        className,
      )}
      style={{ transform: `rotate(${tilt}deg)` }}
    >
      {children}
    </span>
  );
}
