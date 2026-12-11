import type { CSSProperties, ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * The paper kit for case files: a file board with its papers, the printed cover form, the
 * cotton tape and its knot, and the two rubber stamps. Everything here is drawn, not
 * photographed, so it stays crisp on a projector and costs no images. Decorative pieces are
 * hidden from screen readers; the words that matter are always real text.
 */

/** A stable 0..1 from a string and a salt: each file gets its own tilt, stamp angle and wear. */
export function wobble(id: string, salt: number): number {
  let h = 2166136261 ^ salt;
  for (let i = 0; i < id.length; i++) {
    h ^= id.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) % 10007) / 10007;
}

/** Small capitals printed on the cover form, the way a file-cover press sets them. */
export function Printed({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "font-print text-[10px] leading-none tracking-[0.2em] text-print/80 uppercase",
        className,
      )}
    >
      {children}
    </span>
  );
}

/** A printed rule with something written on it in pen. */
export function PenLine({
  children,
  label,
  className,
  size = "md",
}: {
  children: ReactNode;
  /** Printed at the right end of the rule: "Petitioner", "Respondent". */
  label?: string;
  className?: string;
  size?: "md" | "lg" | "xl";
}) {
  return (
    <span
      className={cn(
        "flex items-baseline gap-2 border-b border-dotted border-print/45 pb-0.5",
        className,
      )}
    >
      <span
        className={cn(
          "min-w-0 flex-1 truncate font-pen font-bold text-pen",
          size === "md" && "text-[17px] leading-[1.35]",
          size === "lg" && "text-[23px] leading-[1.25]",
          size === "xl" && "text-[30px] leading-[1.1]",
        )}
      >
        {children}
      </span>
      {label && <Printed className="shrink-0 text-[8.5px]">{label}</Printed>}
    </span>
  );
}

/**
 * Cotton file tape across the cover, wrapping round both edges, tied in a knot near the right.
 * Red when the file is the next one due (lal fita), plain cotton otherwise. Sits in the flow,
 * full bleed, so writing never runs under it.
 */
export function Tape({
  red = false,
  knotAt = 0.8,
  tied = true,
}: {
  red?: boolean;
  knotAt?: number;
  /** False for a new file: the knot is tied (animated) when it is filed. */
  tied?: boolean;
}) {
  const colour = red ? "var(--color-ember)" : "var(--color-tape)";
  return (
    <span aria-hidden="true" data-tape className="relative -mx-7 -mr-5 block h-[15px]">
      <span className="weave absolute inset-0" style={{ backgroundColor: colour }} />
      {/* Where the tape turns round the board edge it shows its underside, a shade darker. */}
      <span
        className="absolute inset-y-0 left-0 w-[3px]"
        style={{ backgroundColor: colour, filter: "brightness(0.7)" }}
      />
      <span
        className="absolute inset-y-0 right-0 w-[3px]"
        style={{ backgroundColor: colour, filter: "brightness(0.7)" }}
      />
      <svg
        aria-hidden="true"
        viewBox="0 0 64 56"
        data-knot
        className="absolute -top-[19px] h-[48px] w-[55px] -translate-x-1/2"
        style={{
          left: `${knotAt * 100}%`,
          color: colour,
          transform: tied ? undefined : "scale(0)",
        }}
      >
        {/* Two loops, a knot and two loose ends, drawn as a flat ribbon with a darker fold. */}
        <path
          d="M30 23c-6-12-22-16-25-7-3 8 11 13 25 9z"
          fill="currentColor"
          stroke="rgb(0 0 0 / .22)"
          strokeWidth=".8"
        />
        <path
          d="M34 23c6-12 22-16 25-7 3 8-11 13-25 9z"
          fill="currentColor"
          stroke="rgb(0 0 0 / .22)"
          strokeWidth=".8"
        />
        <path d="M14 18c5 1 11 3 15 6" stroke="rgb(0 0 0 / .14)" strokeWidth="1.2" fill="none" />
        <path d="M50 18c-5 1-11 3-15 6" stroke="rgb(0 0 0 / .14)" strokeWidth="1.2" fill="none" />
        <path
          d="M29 27c-3 9-9 17-15 25l5 2c6-7 11-15 13-25z"
          fill="currentColor"
          stroke="rgb(0 0 0 / .2)"
          strokeWidth=".8"
        />
        <path
          d="M35 27c2 9 6 18 10 26l5-1c-4-8-8-17-11-26z"
          fill="currentColor"
          stroke="rgb(0 0 0 / .2)"
          strokeWidth=".8"
        />
        <rect
          x="27"
          y="20"
          width="10"
          height="9"
          rx="3"
          fill="currentColor"
          stroke="rgb(0 0 0 / .3)"
          strokeWidth=".9"
        />
      </svg>
    </span>
  );
}

/**
 * The red rubber stamp of the last outcome: double-ruled, thumped on at an angle, the ink
 * worn where the pad was dry. Decorative: the outcome is also said in words nearby.
 */
export function OutcomeStamp({
  children,
  tilt,
  className,
  style,
}: {
  children: ReactNode;
  tilt: number;
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <span
      aria-hidden="true"
      className={cn("ink inline-block text-stamp-ink", className)}
      style={{ transform: `rotate(${tilt}deg)`, ...style }}
    >
      <span className="block rounded-[4px] border-[2.5px] border-current p-[2px]">
        <span className="block rounded-[2px] border border-current px-2 py-[3px] text-[12px] leading-none font-bold tracking-[0.16em] uppercase">
          {children}
        </span>
      </span>
    </span>
  );
}

/**
 * The date stamp: a clerk's rubber date stamp in blue-black ink. The date is always whole,
 * weekday and year included. `label` is the stamp's top line ("Next date").
 */
export function DateStamp({
  label,
  weekday,
  date,
  className,
}: {
  label: string;
  weekday?: string;
  /** "10 December 2026", or a phrase when there is no date. */
  date: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "ink inline-flex -rotate-[1.5deg] flex-col items-start rounded-[5px] border-2 border-pen/80 px-2.5 pt-1.5 pb-1 text-pen uppercase",
        className,
      )}
    >
      <span className="text-[8.5px] leading-none font-semibold tracking-[0.24em] opacity-80">
        {label}
      </span>
      {weekday && (
        <span className="mt-1 text-[12px] leading-none font-bold tracking-[0.14em]">{weekday}</span>
      )}
      <span className="mt-0.5 text-[14px] leading-[1.15] font-bold tracking-[0.04em] whitespace-nowrap">
        {date}
      </span>
    </span>
  );
}

/**
 * The file itself: the back board, the papers between the boards (their edges showing, more
 * of them for a file with more hearings), the cover with its grain, two punched holes with a
 * green treasury tag, a worn corner on some, and a paper flag pushed in behind the cover.
 */
export function FileBoard({
  id,
  sheets = 2,
  flag,
  children,
  className,
  coverClassName,
}: {
  /** Seeds the wear, so the same file always looks the same. */
  id: string;
  sheets?: number;
  flag?: { text: string; red: boolean } | null;
  children: ReactNode;
  className?: string;
  coverClassName?: string;
}) {
  const papers = Array.from({ length: Math.max(0, Math.min(sheets, 5)) }, (_, i) => i + 1);
  const depth = papers.length * 1.6 + 2.5;
  const worn = wobble(id, 7) > 0.55;

  return (
    <span data-board className={cn("relative block", className)}>
      {flag && (
        <span
          aria-hidden="true"
          className={cn(
            "absolute -top-[24px] z-0 flex h-10 w-[78px] justify-center rounded-t-[4px] pt-[3px] font-pen text-[15px] leading-none font-bold",
            flag.red ? "bg-ember text-on-ember" : "bg-sheet text-pencil",
          )}
          style={{
            left: `${52 + wobble(id, 3) * 18}%`,
            transform: `rotate(${(wobble(id, 4) - 0.5) * 5}deg)`,
          }}
        >
          {flag.text}
        </span>
      )}

      <span
        aria-hidden="true"
        className="absolute inset-0 rounded-[6px_9px_8px_5px] bg-board-edge"
        style={{ transform: `translate(${depth}px, ${depth}px)` }}
      />
      {papers.reverse().map((n) => (
        <span
          key={n}
          aria-hidden="true"
          data-sheet
          className="absolute inset-0 rounded-[3px] border-r border-b border-sheet-edge bg-sheet"
          style={{
            transform: `translate(${n * 1.6}px, ${n * 1.6}px) rotate(${(wobble(id, n) - 0.5) * 0.9}deg)`,
          }}
        />
      ))}

      <span
        data-cover
        className={cn(
          "grain relative z-[1] flex h-full flex-col overflow-hidden rounded-[6px_9px_8px_5px] bg-board text-print",
          coverClassName,
        )}
        style={
          worn
            ? {
                clipPath:
                  "polygon(0 0, 100% 0, 100% calc(100% - 20px), calc(100% - 20px) 100%, 0 100%)",
              }
            : undefined
        }
      >
        <Holes />
        {children}
      </span>
      {worn && (
        <span
          aria-hidden="true"
          data-fold
          className="absolute right-0 bottom-0 z-[2] size-5 rounded-tl-[3px] bg-[#d9bf94]"
          style={{ clipPath: "polygon(0 0, 100% 0, 0 100%)" }}
        />
      )}
    </span>
  );
}

/** Two punched holes on the left with a green treasury tag laced through them. */
function Holes() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 16 120"
      className="pointer-events-none absolute top-1/2 left-[5px] z-[2] h-[120px] w-4 -translate-y-1/2"
    >
      <circle cx="8" cy="14" r="3.6" fill="var(--color-sheet)" />
      <circle cx="8" cy="106" r="3.6" fill="var(--color-sheet)" />
      <circle cx="8" cy="14" r="3.6" fill="none" stroke="rgb(0 0 0 / .28)" strokeWidth="1" />
      <circle cx="8" cy="106" r="3.6" fill="none" stroke="rgb(0 0 0 / .28)" strokeWidth="1" />
      <path
        d="M8 14c-4 24 4 40 0 60-2 12 1 22 0 32"
        stroke="var(--color-tag)"
        strokeWidth="2.4"
        strokeLinecap="round"
        fill="none"
      />
      <path
        d="M8 14c-4 24 4 40 0 60"
        stroke="rgb(255 255 255 / .25)"
        strokeWidth=".8"
        fill="none"
      />
      <rect
        x="5.6"
        y="2"
        width="4.8"
        height="9"
        rx="1.6"
        fill="#9a9a95"
        transform="rotate(-8 8 6)"
      />
      <rect
        x="5.6"
        y="109"
        width="4.8"
        height="9"
        rx="1.6"
        fill="#9a9a95"
        transform="rotate(10 8 113)"
      />
    </svg>
  );
}
