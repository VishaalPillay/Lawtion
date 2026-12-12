import { Link } from "@tanstack/react-router";
import { format, parseISO } from "date-fns";
import { ArrowRight, Check } from "lucide-react";
import { useState } from "react";
import { byNextDate, type Diary, type DiaryCase, daysUntil } from "@/features/diary/diary";
import type { Schemas } from "@/lib/api/client";
import { tick } from "@/lib/haptics";
import { cn } from "@/lib/utils";

type Owner = Schemas["TaskOwner"];

const GROUPS: { owner: Owner; title: string }[] = [
  { owner: "lawyer", title: "You" },
  { owner: "client", title: "Your client" },
  { owner: "opposite_party", title: "The other side" },
];

function hearing(c: DiaryCase | undefined, now: Date): string | null {
  if (!c?.nextDate) return null;
  const d = daysUntil(c, now);
  if (d === null || d < 0) return null;
  if (d === 0) return "hearing today";
  if (d === 1) return "hearing tomorrow";
  return `hearing ${format(parseISO(c.nextDate), "EEEE, d MMMM yyyy")}`;
}

/**
 * What has to be done before the hearings, in plain words: yours, your client's and the
 * other side's, each under its case and when that case is next heard. A tap ticks it and a
 * pen line strikes it through; it stays in place on this visit, so a wrong tap is undone with
 * another. Ticks save to the diary just as they do on the Tasks page.
 */
export function TodoList({
  diary,
  now,
  onToggle,
}: {
  diary: Diary;
  now: Date;
  onToggle: (taskId: string) => void;
}) {
  // Ticked or unticked on this visit: they stay where they are until the next visit.
  const [kept, setKept] = useState<ReadonlySet<string>>(() => new Set());
  const cases = new Map(diary.cases.map((c) => [c.id, c]));
  const order = new Map([...diary.cases].sort(byNextDate).map((c, i) => [c.id, i]));
  const shown = diary.tasks
    .filter((t) => !t.done || kept.has(t.id))
    .sort((a, b) => (order.get(a.caseId) ?? 99) - (order.get(b.caseId) ?? 99));
  const open = diary.tasks.filter((t) => !t.done).length;

  const toggle = (id: string) => {
    tick();
    setKept((k) => new Set(k).add(id));
    onToggle(id);
  };

  return (
    <section aria-labelledby="todo-title" className="mt-14">
      <div data-reveal className="flex items-baseline justify-between">
        <h2 id="todo-title" className="text-[30px] leading-[1.1] font-light tracking-[-0.03em]">
          to do
        </h2>
        <span className="text-[15px] font-medium text-ink-dim">
          {open === 0 ? "all done" : `${open} open`}
        </span>
      </div>

      {shown.length === 0 ? (
        <p data-reveal className="mt-3 text-[18px] leading-[1.35] font-medium">
          Nothing to do. Every task is ticked off.
        </p>
      ) : (
        GROUPS.map(({ owner, title }) => {
          const tasks = shown.filter((t) => t.owner === owner);
          if (tasks.length === 0) return null;
          return (
            <div key={owner} data-reveal className="mt-5">
              <h3 className="text-[15px] font-semibold text-ink-dim">{title}</h3>
              <ul aria-label={title} className="mt-1">
                {tasks.map((t) => {
                  const c = cases.get(t.caseId);
                  const when = hearing(c, now);
                  return (
                    <li key={t.id} className="flex items-start gap-2 border-b border-line py-2">
                      <label className="-ml-1.5 flex size-12 shrink-0 cursor-pointer items-center justify-center rounded-full has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ink">
                        <input
                          type="checkbox"
                          checked={t.done}
                          aria-label={t.description}
                          onChange={() => toggle(t.id)}
                          className="sr-only"
                        />
                        <span
                          aria-hidden="true"
                          className={cn(
                            "flex size-7 items-center justify-center rounded-full border-2 transition-[background-color,border-color,transform] duration-300 ease-spring",
                            t.done
                              ? "scale-110 border-ember bg-ember text-on-ember"
                              : "scale-100 border-ink-dim",
                          )}
                        >
                          <Check
                            aria-hidden="true"
                            strokeWidth={3}
                            className={cn(
                              "size-4 transition-transform duration-300 ease-spring",
                              t.done ? "scale-100" : "scale-0",
                            )}
                          />
                        </span>
                      </label>
                      <div className="min-w-0 flex-1 pt-2.5 pb-1">
                        {/* The pen line: a background that grows across the words, line by
                            line, as if struck through by hand. */}
                        <p
                          className={cn(
                            "text-[17px] leading-[1.4] font-medium transition-colors duration-500",
                            t.done && "text-ink-dim",
                          )}
                        >
                          <span
                            className={cn(
                              "bg-[linear-gradient(var(--color-ember),var(--color-ember))] bg-no-repeat [background-position:0_58%] transition-[background-size] duration-500 ease-out",
                              t.done ? "[background-size:100%_2px]" : "[background-size:0%_2px]",
                            )}
                          >
                            {t.description}
                          </span>
                        </p>
                        {c && (
                          <p className="mt-0.5 text-[14px] leading-[1.4] font-medium text-ink-dim">
                            {c.title}
                            {when ? ` · ${when}` : ""}
                          </p>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </div>
          );
        })
      )}

      <Link
        to="/tasks"
        data-reveal
        className="mt-4 flex min-h-12 items-center gap-1.5 text-[15px] font-medium text-ink-dim"
      >
        All tasks, done ones too
        <ArrowRight aria-hidden="true" className="size-4" />
      </Link>
    </section>
  );
}
