import { Link, useNavigate, useParams, useSearch } from "@tanstack/react-router";
import { format, parseISO } from "date-fns";
import { CircleCheck, Mic } from "lucide-react";
import { useRef, useState } from "react";
import { BackButton } from "@/components/layout/BackButton";
import { EmptyState, Page } from "@/components/layout/Page";
import { rupees } from "@/features/capture/intent";
import {
  type Diary,
  type DiaryCase,
  daysUntil,
  useDiary,
  useToggleTask,
} from "@/features/diary/diary";
import { outcomeStamp } from "@/features/diary/format";
import { CaseMoney } from "@/features/money/CaseMoney";
import { warmAudio } from "@/lib/audio/mic";
import { cn } from "@/lib/utils";
import { CaseFacts } from "./CaseFacts";
import { CaseHead } from "./CaseHead";
import { CaseParties } from "./CaseParties";
import { CaseTasks } from "./CaseTasks";
import { FileInside } from "./FileInside";
import { useFileLanding } from "./openFile";

/** "Tomorrow", "In 5 days": how far off it is, in the words a lawyer would say. */
const away = (days: number) => (days === 0 ? "Today" : days === 1 ? "Tomorrow" : `In ${days} days`);

/** The next hearing, the one focal thing on this sheet, with the way to record it. */
function NextHearing({ c, now }: { c: DiaryCase; now: Date }) {
  const d = daysUntil(c, now);
  const date = c.nextDate ? parseISO(c.nextDate) : null;
  const isToday = d === 0;
  const about = [c.purpose && `For ${c.purpose.toLowerCase()}`, c.item && `item ${c.item}`]
    .filter(Boolean)
    .join(" · ");
  return (
    <section aria-label="Next hearing">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-[15px] leading-[1.4] text-ink-dim">Next hearing</h2>
        {date && d !== null && d >= 0 && (
          <p
            className={cn(
              "text-[15px] leading-[1.4] font-medium",
              d <= 1 ? "text-stamp-ink" : "text-ink-dim",
            )}
          >
            {away(d)}
          </p>
        )}
      </div>
      {date && d !== null && d >= 0 ? (
        <>
          <p className="mt-1.5 flex items-center gap-3.5">
            <span className="sr-only">{format(date, "EEEE, d MMMM yyyy")}</span>
            <span
              aria-hidden="true"
              className="font-display text-[64px] leading-[0.85] tracking-[-0.04em] tabular-nums"
            >
              {format(date, "d")}
            </span>
            <span aria-hidden="true" className="flex flex-col text-[19px] leading-[1.3]">
              <span className="font-medium">{format(date, "EEEE")}</span>
              <span>{format(date, "MMMM yyyy")}</span>
            </span>
          </p>
          {about && <p className="mt-3 text-[17px] leading-[1.4]">{about}</p>}
        </>
      ) : (
        <p className="mt-1 font-display text-[27px] leading-[1.15] tracking-[-0.015em]">
          No date listed
        </p>
      )}
      <Link
        to="/capture"
        search={{ case: c.id, listen: true }}
        onClick={warmAudio}
        className={cn(
          "mt-4 flex h-14 items-center justify-center gap-2 rounded-full text-[17px] font-medium transition-transform duration-300 ease-spring active:scale-96",
          isToday ? "bg-ember text-on-ember" : "bg-accent text-on-accent",
        )}
      >
        <Mic aria-hidden="true" className="size-5" />
        {isToday ? "Record today's update" : "Record an update"}
      </Link>
    </section>
  );
}

/** Every hearing so far, newest first: the date in the margin, what happened beside it. */
function Hearings({ c }: { c: DiaryCase }) {
  return (
    <section aria-label="Hearings">
      <h2 className="mb-2 flex min-h-12 items-center font-display text-[21px] leading-[1.2]">
        Hearings so far
      </h2>
      {c.history.length === 0 ? (
        <p className="border-t border-line pt-4 text-[17px] leading-[1.45] text-ink-dim">
          No hearings recorded yet.
        </p>
      ) : (
        <ol className="border-b border-line">
          {c.history.map((h) => {
            const date = parseISO(h.date);
            return (
              <li key={h.id} className="flex gap-4 border-t border-line py-4">
                <span
                  aria-hidden="true"
                  className="flex w-[60px] shrink-0 flex-col text-[15px] leading-[1.4] text-ink-dim"
                >
                  <span className="text-[17px] font-medium text-ink">{format(date, "d MMM")}</span>
                  <span>{format(date, "EEE")}</span>
                  <span>{format(date, "yyyy")}</span>
                </span>
                <span className="flex min-w-0 flex-col gap-1 text-[17px] leading-[1.4]">
                  <span className="sr-only">{format(date, "EEEE, d MMMM yyyy")}</span>
                  <span className="font-medium">{outcomeStamp(h.outcome)}</span>
                  {h.purpose && <span>Next for {h.purpose.toLowerCase()}</span>}
                  {h.note && <span>{h.note}</span>}
                  {h.directions.map((dir) => (
                    <span key={dir}>Court directed: {dir}</span>
                  ))}
                  {(h.fee || !h.appeared) && (
                    <span
                      className={cn(
                        "text-[15px]",
                        h.fee && !h.fee.paid ? "font-medium text-missing" : "text-ink-dim",
                      )}
                    >
                      {h.fee
                        ? `Fee ${rupees(h.fee.amountPaise)} · ${h.fee.paid ? "paid" : "due"}`
                        : "Did not appear · no fee"}
                    </span>
                  )}
                  <span
                    className={cn(
                      "flex items-center gap-1.5 text-[15px]",
                      h.shared ? "font-medium text-positive" : "text-ink-dim",
                    )}
                  >
                    {h.shared && <CircleCheck aria-hidden="true" className="size-4" />}
                    {h.shared ? "Update shared with client" : "Client update not shared"}
                  </span>
                </span>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

/**
 * A case: the inside of its file. The first sheet is the one the file opened onto (see
 * openFile), so the page is the same object the lawyer just untied; tasks, fees and past
 * hearings are behind their own dividers.
 */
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
  const [front, setFront] = useState("case");
  // The push opens the file at its fees, where that reminder is.
  if (remind && front !== "fees") setFront("fees");
  // Opened from a file on the Cases desk: the page lands over the opening file.
  useFileLanding(page);
  const c = diary.cases.find((x) => x.id === caseId);
  if (!c) {
    return (
      <Page title="Case not found" back="/cases">
        <EmptyState>This case is not in your diary on this device.</EmptyState>
      </Page>
    );
  }

  const tasks = diary.tasks.filter((t) => t.caseId === c.id);

  return (
    <main ref={page} className="mx-auto max-w-md pt-[calc(env(safe-area-inset-top)+12px)]">
      <header className="flex min-h-12 items-center px-4">
        <BackButton fallback="/cases" />
      </header>
      <FileInside
        front={front}
        onFront={setFront}
        dividers={[
          {
            key: "case",
            label: "Case",
            panel: (
              <>
                <CaseHead c={c} />
                <CaseParties c={c} />
                <NextHearing c={c} now={now} />
                <CaseFacts c={c} />
              </>
            ),
          },
          {
            key: "tasks",
            label: "Tasks",
            count: tasks.filter((t) => !t.done).length,
            panel: <CaseTasks caseId={c.id} tasks={tasks} onToggle={onToggleTask} />,
          },
          {
            key: "fees",
            label: "Fees",
            panel: <CaseMoney c={c} remind={remind} onRemindShown={onRemindShown} />,
          },
          {
            key: "hearings",
            label: "Hearings",
            count: c.history.length,
            panel: <Hearings c={c} />,
          },
        ]}
      />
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
