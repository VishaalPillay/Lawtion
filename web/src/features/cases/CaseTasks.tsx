import { Check, Plus } from "lucide-react";
import { useState } from "react";
import { Sheet } from "@/components/ui/Sheet";
import { OWNERS } from "@/features/confirm/draft";
import type { DiaryTask } from "@/features/diary/diary";
import { AddTaskForm } from "@/features/tasks/AddTaskForm";
import { cn } from "@/lib/utils";

/** What is to be done in this case, and by whom. A ticked one stays, so a mis-tap is easy to undo. */
export function CaseTasks({
  caseId,
  tasks,
  onToggle,
}: {
  caseId: string;
  tasks: DiaryTask[];
  onToggle: (taskId: string) => void;
}) {
  const [adding, setAdding] = useState(false);
  return (
    <section aria-label="Tasks">
      <div className="mb-2 flex min-h-12 items-center justify-between gap-3">
        <h2 className="font-display text-[21px] leading-[1.2]">Tasks</h2>
        <button
          type="button"
          onClick={() => setAdding(true)}
          className="flex h-12 items-center gap-1.5 rounded-full border border-pill-line pr-4 pl-3 text-[15px] font-medium transition-transform duration-300 ease-spring active:scale-96"
        >
          <Plus aria-hidden="true" className="size-[18px]" />
          Add a task
        </button>
      </div>
      {tasks.length === 0 ? (
        <p className="border-t border-line pt-4 text-[17px] leading-[1.45] text-ink-dim">
          Nothing to do in this case.
        </p>
      ) : (
        <ul className="border-b border-line">
          {tasks.map((t) => (
            <li key={t.id} className="border-t border-line">
              <label className="flex min-h-16 cursor-pointer items-center gap-3.5 py-3">
                <span className="relative flex size-6 shrink-0 items-center justify-center">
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
                      "text-[17px] leading-[1.4] font-medium",
                      t.done && "text-ink-dim line-through",
                    )}
                  >
                    {t.description}
                  </span>
                  <span className="text-[15px] leading-[1.4] text-ink-dim">
                    {OWNERS.find((o) => o.value === t.owner)?.label ?? "Someone"}
                  </span>
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
      <Sheet open={adding} title="Add a task" onClose={() => setAdding(false)}>
        <AddTaskForm caseId={caseId} onDone={() => setAdding(false)} />
      </Sheet>
    </section>
  );
}
