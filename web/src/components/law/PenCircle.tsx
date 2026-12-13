import { type ReactNode, useRef } from "react";
import { gsap, playWhenSeen, useMotion } from "@/lib/gsap";
import { cn } from "@/lib/utils";

/**
 * A word ringed in red pen, the way an advocate marks a diary: one loose stroke that starts
 * and ends past itself. It draws itself once when it arrives.
 */
export function PenCircle({
  children,
  className,
  delay = 0,
}: {
  children: ReactNode;
  className?: string;
  delay?: number;
}) {
  const root = useRef<HTMLSpanElement>(null);
  useMotion(root, () => {
    return playWhenSeen(
      root.current,
      gsap.from("path", {
        strokeDashoffset: 100,
        duration: 0.7,
        delay,
        ease: "power2.inOut",
        paused: true,
      }),
    );
  });
  return (
    <span ref={root} className={cn("relative inline-block px-3 py-1", className)}>
      {children}
      <svg
        aria-hidden="true"
        viewBox="0 0 200 80"
        preserveAspectRatio="none"
        className="pointer-events-none absolute inset-0 size-full overflow-visible text-stamp-ink"
      >
        <path
          d="M128 5 C 60 -2, 4 14, 5 42 C 6 70, 78 79, 126 74 C 176 69, 199 52, 194 32 C 189 12, 138 3, 92 9"
          pathLength={100}
          strokeDasharray={100}
          fill="none"
          stroke="currentColor"
          strokeWidth={2.5}
          strokeLinecap="round"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
    </span>
  );
}
