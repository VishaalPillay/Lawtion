import { Link, useNavigate, useParams, useSearch } from "@tanstack/react-router";
import { format, parseISO } from "date-fns";
import { ChevronLeft, CircleCheck, Mic, Phone, Plus } from "lucide-react";
import { useRef, useState } from "react";
import { Stamp } from "@/components/law/Stamp";
import { EmptyState, Page } from "@/components/layout/Page";
import { SectionTitle } from "@/components/layout/SectionTitle";
import { Sheet } from "@/components/ui/Sheet";
import { rupees } from "@/features/capture/intent";
import {
  type Diary,
  type DiaryCase,
  dayLabel,
  daysUntil,
  useDiary,
  useToggleTask,
} from "@/features/diary/diary";
import { outcomeStamp, stampDay } from "@/features/diary/format";
import { NotebookSlip } from "@/features/diary/NotebookSlip";
import { LANGUAGES } from "@/features/messages/compose";
import { displayPhone } from "@/features/messages/whatsapp";
import { CaseMoney } from "@/features/money/CaseMoney";
import { AddTaskForm } from "@/features/tasks/AddTaskForm";
import { cn } from "@/lib/utils";
import { useFileLanding } from "./openFile";

const backLink =
  "flex h-11 items-center gap-1.5 rounded-full border border-line bg-pill pr-[18px] pl-3 text-[15px] font-medium text-ink backdrop-blur-[18px]";

/** The next hearing, the one focal thing on this screen, with the way to record it. */
function NextHearing({ c, now }: { c: DiaryCase; now: Date }) {
  const d = daysUntil(c, now);
  const date = c.nextDate ? parseISO(c.nextDate) : null;
  const isToday = d === 0;
  return (
    <section aria-label="Next hearing" className="relative mt-6 rounded-[28px] bg-manila p-6">
      {date && d !== null && d >= 0 ? (
        <>
          <p className="text-[15px] font-medium text-on-manila-dim">
            Next hearing · {dayLabel(date, now)}
          </p>
          <span aria-hidden="true" className="absolute top-5 right-5">
            <Stamp tilt={-9}>{c.nextDate ? stampDay(c.nextDate, now) : ""}</Stamp>
          </span>
          <p className="mt-2 flex items-end gap-4">
            <span className="text-[112px] leading-[0.82] font-display tracking-[-0.03em]">
              {format(date, "d")}
            </span>
            <span className="flex flex-col pb-1 text-[21px] leading-[1.3]">
              <span>{format(date, "EEEE")}</span>
              <span>{format(date, "MMMM yyyy")}</span>
            </span>
          </p>
          <p className="mt-4 text-[17px] leading-[1.45]">
            {[c.purpose && `For ${c.purpose.toLowerCase()}`, c.courtHall, c.courtName]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </>
      ) : (
        <p className="text-[34px] leading-[1.1] font-display tracking-[-0.01em]">No date listed</p>
      )}
      <Link
        to="/capture"
        search={{ case: c.id }}
        className={cn(
          "mt-5 flex h-13 items-center justify-center gap-2 rounded-full text-[17px] font-medium transition-transform duration-300 ease-spring active:scale-96",
          isToday ? "bg-accent text-on-accent" : "border-[1.5px] border-ink text-ink",
        )}
      >
        <Mic aria-hidden="true" className="size-5" />
        {isToday ? "Record today's update" : "Record an update"}
      </Link>
    </section>
  );
}

export function CaseDetailView({
  diary,
  caseId,
  now,
  onToggleTask,
  remind,
  onRemindShown,
}: {
  diary: Diary;
  caseId: string;
  now: Date;
  onToggleTask: (taskId: string) => void;
  /** A hearing whose fee reminder opens at once (from the 7 pm push). */
  remind?: string;
  onRemindShown?: () => void;
}) {
  const page = useRef<HTMLElement>(null);
  const [addingTask, setAddingTask] = useState(false);
  // Opened from a file on the Cases desk: the page lands over the opening file.
  useFileLanding(page);
  const c = diary.cases.find((x) => x.id === caseId);
  if (!c) {
    return (
      <Page
        title="Case not found"
        action={
          <Link to="/cases" className={backLink}>
            <ChevronLeft aria-hidden="true" className="size-[18px]" />
            Cases
          </Link>
        }
      >
        <EmptyState>This case is not in your diary on this device.</EmptyState>
      </Page>
    );
  }

  const tasks = diary.tasks.filter((t) => t.caseId === c.id);
  const language = LANGUAGES.find((l) => l.value === c.clientLanguage)?.name;

  return (
    <main
      ref={page}
      className="mx-auto max-w-md px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-36"
    >
      <header className="flex min-h-11 items-center">
        <Link to="/cases" className={backLink}>
          <ChevronLeft aria-hidden="true" className="size-[18px]" />
          Cases
        </Link>
      </header>

      <h1 className="mt-5 text-[34px] leading-[1.1] font-display tracking-[-0.01em]">{c.title}</h1>
      <p className="mt-1 text-[15px] leading-[1.45] font-medium text-ink-dim">
        {[c.caseNumber, c.category].filter(Boolean).join(" · ")}
      </p>

      <NextHearing c={c} now={now} />

      <section className="mt-8">
        <SectionTitle
          title="Tasks"
          action={
            <button
              type="button"
              onClick={() => setAddingTask(true)}
              className="flex h-11 items-center gap-1.5 rounded-full border border-line bg-pill pr-4 pl-3 text-[15px] font-medium text-ink"
            >
              <Plus aria-hidden="true" className="size-[18px]" />
              Add a task
            </button>
          }
        />
        {tasks.length > 0 && <NotebookSlip tasks={tasks} onToggle={onToggleTask} />}
      </section>
      <Sheet open={addingTask} title="Add a task" onClose={() => setAddingTask(false)}>
        <AddTaskForm caseId={c.id} onDone={() => setAddingTask(false)} />
      </Sheet>

      <CaseMoney c={c} remind={remind} onRemindShown={onRemindShown} />

      {c.clientName && (
        <section className="mt-8">
          <SectionTitle title="Client" />
          <div className="flex min-h-16 items-center gap-3 border-y border-line py-3">
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="text-lg font-medium">{c.clientName}</span>
              <span className="text-[15px] leading-[1.45] font-medium text-ink-dim">
                {[
                  c.clientPhone && displayPhone(c.clientPhone),
                  language && `Updates in ${language}`,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </span>
            {c.clientPhone && (
              <a
                href={`tel:${c.clientPhone}`}
                aria-label={`Call ${c.clientName}`}
                className="flex size-12 shrink-0 items-center justify-center rounded-full border border-line bg-pill text-ink"
              >
                <Phone aria-hidden="true" className="size-5" />
              </a>
            )}
          </div>
        </section>
      )}

      <section className="mt-8">
        <SectionTitle
          title="Hearings"
          meta={c.history.length ? undefined : "No hearings recorded yet."}
        />
        {c.history.length > 0 && (
          <ol className="border-b border-line">
            {c.history.map((h) => {
              const date = parseISO(h.date);
              return (
                <li key={h.id} className="flex gap-4 border-t border-line py-4">
                  <span className="flex w-12 shrink-0 flex-col items-center pt-0.5">
                    <span className="text-[13px] font-medium text-ink-dim">
                      {format(date, "EEE")}
                    </span>
                    <span className="text-[26px] leading-none font-light tabular-nums">
                      {format(date, "d")}
                    </span>
                    <span className="text-[13px] font-medium text-ink-dim">
                      {format(date, "MMM")}
                    </span>
                  </span>
                  <span className="flex min-w-0 flex-col gap-1">
                    <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <Stamp tilt={-4} size="sm">
                        {outcomeStamp(h.outcome)}
                      </Stamp>
                      {h.purpose && (
                        <span className="text-[15px] font-medium text-ink-dim">
                          next for {h.purpose.toLowerCase()}
                        </span>
                      )}
                    </span>
                    <span className="sr-only">{format(date, "EEEE, d MMMM yyyy")}</span>
                    {h.note && <span className="text-[15px] leading-[1.45]">{h.note}</span>}
                    {h.directions.map((dir) => (
                      <span key={dir} className="text-[15px] leading-[1.45] text-ink-dim">
                        Court directed: {dir}
                      </span>
                    ))}
                    {(h.fee || !h.appeared) && (
                      <span
                        className={cn(
                          "text-[13px] font-medium",
                          h.fee && !h.fee.paid ? "text-ember" : "text-ink-dim",
                        )}
                      >
                        {h.fee
                          ? `Fee ${rupees(h.fee.amountPaise)} · ${h.fee.paid ? "paid" : "due"}`
                          : "Did not appear · no fee"}
                      </span>
                    )}
                    <span
                      className={cn(
                        "mt-1 flex items-center gap-1 text-[13px] font-medium",
                        h.shared ? "text-positive" : "text-ink-dim",
                      )}
                    >
                      {h.shared && <CircleCheck aria-hidden="true" className="size-3.5" />}
                      {h.shared ? "Update shared with client" : "Client update not shared"}
                    </span>
                  </span>
                </li>
              );
            })}
          </ol>
        )}
      </section>
    </main>
  );
}

export function CaseDetailPage() {
  const { caseId } = useParams({ from: "/cases/$caseId" });
  const { remind } = useSearch({ from: "/cases/$caseId" });
  const navigate = useNavigate();
  const { data } = useDiary();
  const toggleTask = useToggleTask();
  const [now] = useState(() => new Date());
  if (!data) return null;
  return (
    <CaseDetailView
      diary={data}
      caseId={caseId}
      now={now}
      onToggleTask={toggleTask}
      remind={remind}
      // Shown once: Back or a reload doesn't open it again.
      onRemindShown={() =>
        void navigate({ to: "/cases/$caseId", params: { caseId }, search: {}, replace: true })
      }
    />
  );
}
