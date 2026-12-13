import { type KeyboardEvent, type ReactNode, useId, useRef, useState } from "react";
import { cn } from "@/lib/utils";

export interface Divider {
  key: string;
  label: string;
  /** Shown beside the label: how many are waiting behind this divider. */
  count?: number;
  panel: ReactNode;
}

/**
 * The inside of an opened case file: its back board, the papers kept behind tabbed dividers, and
 * the one in front the sheet on screen. Punched and laced on the left with the green tag, as the cover
 * was. The tabs are real ones: arrow keys move along them.
 */
export function FileInside({
  dividers,
  front,
  onFront,
}: {
  dividers: Divider[];
  front: string;
  onFront: (key: string) => void;
}) {
  const id = useId();
  const list = useRef<HTMLDivElement>(null);
  // The first sheet comes in with the opening file; only the ones turned to after it slide up.
  const [turned, setTurned] = useState(false);
  const show = dividers.find((d) => d.key === front) ?? dividers[0];

  const turn = (key: string) => {
    if (key === show?.key) return;
    setTurned(true);
    onFront(key);
  };
  const onKeyDown = (e: KeyboardEvent) => {
    const at = dividers.findIndex((d) => d.key === show?.key);
    const last = dividers.length - 1;
    const to = {
      ArrowRight: at === last ? 0 : at + 1,
      ArrowLeft: at === 0 ? last : at - 1,
      Home: 0,
      End: last,
    }[e.key];
    const next = to === undefined ? undefined : dividers[to];
    if (!next || to === undefined) return;
    e.preventDefault();
    turn(next.key);
    list.current?.querySelectorAll<HTMLElement>("[role=tab]")[to]?.focus();
  };

  return (
    <div data-file className="on-paper mt-2 rounded-t-[14px] bg-board-edge pt-2">
      <div
        ref={list}
        role="tablist"
        aria-label="In this file"
        onKeyDown={onKeyDown}
        className="flex gap-1 px-2"
      >
        {dividers.map((d) => {
          const on = d.key === show?.key;
          return (
            <button
              key={d.key}
              type="button"
              role="tab"
              id={`${id}-${d.key}`}
              aria-selected={on}
              aria-controls={`${id}-panel`}
              tabIndex={on ? 0 : -1}
              onClick={() => turn(d.key)}
              className={cn(
                "flex h-12 flex-auto items-center justify-center gap-1.5 rounded-t-[10px] px-2 text-[15px] font-medium outline-none transition-colors duration-200 focus-visible:ring-2 focus-visible:ring-ember focus-visible:ring-inset",
                on ? "bg-leaf text-ink" : "bg-board text-print active:bg-board-edge",
              )}
            >
              {d.label}
              {!!d.count && (
                <span className="font-normal tabular-nums">
                  <span className="sr-only">, </span>
                  {d.count}
                </span>
              )}
            </button>
          );
        })}
      </div>
      <div
        role="tabpanel"
        id={`${id}-panel`}
        aria-labelledby={`${id}-${show?.key}`}
        data-front
        className="relative min-h-[calc(100dvh-env(safe-area-inset-top)-124px)] bg-leaf pt-4 pr-4 pb-36 pl-7"
      >
        <Lace />
        <div
          key={show?.key}
          className={cn("flex flex-col gap-6", turned && "animate-sheet-in")}
          data-lines
        >
          {show?.panel}
        </div>
      </div>
    </div>
  );
}

/** Two punched holes in the margin with the green treasury tag laced through them. */
function Lace() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 12 112"
      className="pointer-events-none absolute top-7 left-2 h-[112px] w-3"
    >
      {[6, 106].map((y) => (
        <circle key={y} cx="6" cy={y} r="4" fill="var(--color-board-edge)" />
      ))}
      <path d="M6 6v100" stroke="var(--color-tag)" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}
