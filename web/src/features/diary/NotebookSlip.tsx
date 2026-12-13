import { Check } from "lucide-react";
import type { ReactNode } from "react";
import { PenCircle } from "@/components/law/PenCircle";
import { OWNERS } from "@/features/confirm/draft";
import { cn } from "@/lib/utils";
import type { DiaryTask } from "./diary";

/** The zig-zag top edge of a page torn from a notebook. */
function TornEdge() {
  const teeth = Array.from({ length: 35 }, (_, i) => `L${i * 10} ${i % 2 ? 1 : 6}`).join(" ");
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 342 10"
      preserveAspectRatio="none"
      className="block h-2.5 w-full"
    >
      <path d={`M0 10 ${teeth} L342 5 L342 10 Z`} fill="var(--color-paper)" />
    </svg>
  );
}

/** A hand-drawn pen line through a ticked task. */
function Strike() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 190 12"
      preserveAspectRatio="none"
      className="pointer-events-none absolute top-[7px] -left-1 h-3 w-[calc(100%+8px)]"
    >
      <path
        d="M2 7 C 30 2, 60 11, 95 6 S 160 3, 188 7"
        fill="none"
        stroke="var(--color-ink)"
        strokeWidth={2}
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

/**
 * Tasks on a slip torn from the lawyer's notebook: a red margin, the tick in the margin, the
 * task in plain words with who owns it. A ticked task is struck through and marked "done" in
 * pen; it stays where it was so a mis-tap is easy to spot.
 */
export function NotebookSlip({
  header,
  tasks,
  onToggle,
  className,
}: {
  header?: ReactNode;
  tasks: DiaryTask[];
  onToggle: (taskId: string) => void;
  className?: string;
}) {
  return (
    <div className={className}>
      <TornEdge />
      <div className="relative rounded-b-[18px] bg-paper pt-1 pr-4 pb-2.5 pl-11">
        <span
          aria-hidden="true"
          className="absolute inset-y-0 left-8 w-[1.5px] bg-capsule opacity-50"
        />
        {header && (
          <div className="flex min-h-[34px] items-center justify-between gap-3 border-b border-ink/10">
            {header}
          </div>
        )}
        <ul>
          {tasks.map((t, i) => {
            const owner = OWNERS.find((o) => o.value === t.owner)?.label ?? "Someone";
            return (
              <li key={t.id} className={cn(i < tasks.length - 1 && "border-b border-ink/10")}>
                <label
                  className={cn(
                    "relative flex min-h-[58px] cursor-pointer items-center py-2.5",
                    t.done && "pr-24",
                  )}
                >
                  <span className="absolute -left-9 flex size-6 items-center justify-center">
                    <input
                      type="checkbox"
                      checked={t.done}
                      onChange={() => onToggle(t.id)}
                      className="peer size-6 cursor-pointer appearance-none rounded-full border-[1.5px] border-ink-dim checked:border-accent checked:bg-accent"
                    />
                    <Check
                      aria-hidden="true"
                      className="pointer-events-none absolute size-3.5 text-on-accent opacity-0 peer-checked:opacity-100"
                      strokeWidth={3}
                    />
                  </span>
                  <span className="flex min-w-0 flex-col">
                    <span
                      className={cn(
                        "relative self-start text-[17px] leading-snug font-semibold",
                        t.done && "text-ink-dim",
                      )}
                    >
                      {t.description}
                      {t.done && <Strike />}
                    </span>
                    <span className="text-[13px] font-medium text-ink-dim">{owner}</span>
                  </span>
                  {t.done && (
                    <span aria-hidden="true" className="absolute top-3 right-0">
                      <PenCircle className="px-2.5 py-0.5">
                        <span className="font-serif text-[20px] leading-none italic">done</span>
                      </PenCircle>
                    </span>
                  )}
                </label>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}
