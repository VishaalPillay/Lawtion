import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** A handwritten margin note in the lawyer's violet pen. Short asides only, never content. */
export function Scribble({
  children,
  tilt = -6,
  className,
}: {
  children: ReactNode;
  tilt?: number;
  className?: string;
}) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "inline-block font-hand text-[22px] leading-none font-bold text-stamp",
        className,
      )}
      style={{ transform: `rotate(${tilt}deg)` }}
    >
      {children}
    </span>
  );
}

/** A hand-drawn arrow. `d` is the stroke; the head is drawn at its end. */
export function ScribbleArrow({
  className,
  variant = "down-left",
}: {
  className?: string;
  variant?: "down-left" | "up-left" | "down-right";
}) {
  const paths = {
    "down-left": { line: "M38 4 C 34 22, 22 34, 6 40", head: "M14 32 L 6 40 L 16 44" },
    "up-left": { line: "M30 48 C 30 30, 22 16, 6 8", head: "M15 6 L 6 8 L 10 17" },
    "down-right": { line: "M4 4 C 18 4, 28 12, 30 28", head: "M24 22 L 30 29 L 34 21" },
  } as const;
  const p = paths[variant];
  return (
    <svg aria-hidden="true" viewBox="0 0 44 52" fill="none" className={cn("h-13 w-11", className)}>
      <path d={p.line} stroke="currentColor" strokeWidth={2} strokeLinecap="round" />
      <path
        d={p.head}
        stroke="currentColor"
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
