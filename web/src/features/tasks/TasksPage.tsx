import { Link } from "@tanstack/react-router";
import { format, parseISO } from "date-fns";
import { ChevronLeft } from "lucide-react";
import { useEffect, useState } from "react";
import { Segmented } from "@/components/ui/Segmented";
import {
  type Diary,
  type DiaryCase,
  type DiaryTask,
  daysUntil,
  useDiary,
  useToggleTask,
} from "@/features/diary/diary";
import { shortCaseNo } from "@/features/diary/format";
import { NotebookSlip } from "@/features/diary/NotebookSlip";
import { courtCounts, type TaskView, tasksByCase } from "./tasks";

const VIEWS: { value: TaskView; label: string }[] = [
  { value: "yours", label: "Your side" },
  { value: "theirs", label: "Other side" },
  { value: "done", label: "Done" },
];

const EMPTY: Record<TaskView, { title: string; note: string }> = {
  yours: { title: "Nothing to do.", note: "Nothing waiting on you or your clients." },
  theirs: { title: "Nothing pending.", note: "Nothing waiting on the other side." },
  done: { title: "Nothing ticked yet.", note: "Tasks you tick off show here." },
};

const tasks = (n: number) => (n === 1 ? "1 task" : `${n} tasks`);

function hearingLabel(c: DiaryCase, now: Date): string | null {
  const d = daysUntil(c, now);
  if (d === null || !c.nextDate || d < 0) return null;
  if (d === 0) return "hearing today";
  if (d === 1) return "hearing tomorrow";
  return `next ${format(parseISO(c.nextDate), "EEEE, d MMMM yyyy")}`;
}

/**
 * Every task, in plain words: your side's (you and your clients), the other side's, and the
 * ones already done, each case's on a torn notebook slip. Ticking one keeps it in place, and
 * the toast offers to undo it.
 */
export function TasksView({
  diary,
  onToggleTask,
}: {
  diary: Diary;
  onToggleTask: (taskId: string) => void;
}) {
  const [view, setView] = useState<TaskView>("yours");
  const [kept, setKept] = useState<ReadonlySet<string>>(() => new Set());
  const [ticked, setTicked] = useState<DiaryTask | null>(null);
  const [now] = useState(() => new Date());
  const counts = courtCounts(diary);
  const groups = tasksByCase(diary, view, kept);

  useEffect(() => {
    if (!ticked) return;
    const timer = setTimeout(() => setTicked(null), 6000);
    return () => clearTimeout(timer);
  }, [ticked]);

  const changeView = (next: TaskView) => {
    setView(next);
    setKept(new Set());
    setTicked(null);
  };

  const toggle = (taskId: string) => {
    const task = diary.tasks.find((t) => t.id === taskId);
    if (!task) return;
    onToggleTask(taskId);
    setKept((k) => new Set(k).add(taskId));
    setTicked(task.done ? null : task);
  };

  return (
    <main className="mx-auto max-w-md px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-40">
      {/* Tasks live inside Today (the scales open them), so the way out is back to Today. */}
      <Link
        to="/"
        className="mb-6 inline-flex h-11 items-center gap-1 rounded-full border border-pill-line bg-pill pr-4 pl-3 text-[15px] font-medium backdrop-blur-[18px] transition-transform duration-300 ease-spring active:scale-95"
      >
        <ChevronLeft aria-hidden="true" className="size-[18px]" />
        Today
      </Link>
      <h1 className="text-[52px] leading-[0.95] font-extralight tracking-[-0.045em] animate-lift-in">
        your <em className="font-serif text-[58px] font-normal tracking-[-0.01em]">tasks.</em>
      </h1>
      <p className="mt-3 text-[16px] leading-[1.45] font-medium">
        {tasks(counts.yours)} for you and your clients.{" "}
        <span className="text-ink-dim">{tasks(counts.theirs)} waiting on the other side.</span>
      </p>

      <Segmented
        label="Show tasks"
        options={VIEWS}
        value={view}
        onChange={changeView}
        className="mt-6"
      />

      <div className="mt-[22px] flex flex-col gap-5">
        {groups.length === 0 ? (
          <div className="rounded-[18px] bg-paper px-6 py-7">
            <p className="text-[26px] leading-tight font-display">{EMPTY[view].title}</p>
            <p className="mt-1 text-[15px] font-medium text-ink-dim">{EMPTY[view].note}</p>
          </div>
        ) : (
          groups.map((g) => (
            <section key={g.case.id} aria-label={g.case.title}>
              <NotebookSlip
                tasks={g.tasks}
                onToggle={toggle}
                header={
                  <Link
                    to="/cases/$caseId"
                    params={{ caseId: g.case.id }}
                    className="flex min-h-11 min-w-0 flex-1 items-center justify-between gap-3"
                  >
                    <span className="flex min-w-0 flex-col">
                      {g.case.caseNumber && (
                        <span className="font-dots text-[13px] font-black">
                          {shortCaseNo(g.case.caseNumber)}
                        </span>
                      )}
                      <span className="truncate text-[13px] font-medium text-ink-dim">
                        {g.case.title}
                      </span>
                    </span>
                    <span className="shrink-0 text-right text-[13px] font-semibold text-stamp">
                      {hearingLabel(g.case, now)}
                    </span>
                  </Link>
                }
              />
            </section>
          ))
        )}
      </div>

      {ticked && (
        <div
          aria-live="polite"
          className="fixed inset-x-6 bottom-[calc(env(safe-area-inset-bottom)+98px)] z-20 mx-auto flex max-w-[calc(28rem-48px)] items-center justify-between gap-2.5 rounded-full bg-ink py-1.5 pr-1.5 pl-[18px] text-on-accent"
        >
          <p className="min-w-0 truncate text-[15px] font-medium">
            <b className="font-bold">Done.</b> {ticked.description}
          </p>
          <button
            type="button"
            onClick={() => {
              onToggleTask(ticked.id);
              setTicked(null);
            }}
            className="min-h-11 shrink-0 rounded-full bg-on-accent px-4 text-sm font-semibold text-ink"
          >
            Undo
          </button>
        </div>
      )}
    </main>
  );
}

export function TasksPage() {
  const { data } = useDiary();
  const toggleTask = useToggleTask();
  if (!data) return null;
  return <TasksView diary={data} onToggleTask={toggleTask} />;
}
