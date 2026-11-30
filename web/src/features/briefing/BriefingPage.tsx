import { Link } from "@tanstack/react-router";
import { differenceInCalendarDays, format } from "date-fns";
import { useEffect, useRef, useState } from "react";
import { CricketBall } from "@/components/law/CricketBall";
import { Scribble } from "@/components/law/Scribble";
import { PrimaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import { causeListDate, shortCaseNo } from "@/features/diary/format";
import { useCapabilities, useWorkspace } from "@/lib/api/queries";
import { cn } from "@/lib/utils";
import {
  type Briefing,
  type BriefingItem,
  briefingScript,
  canReadAloud,
  isoDay,
  nextCourtDay,
  readAloud,
  readAloudVoiced,
  rowKey,
  useBriefing,
} from "./briefing";

const FULL = "EEEE, d MMMM yyyy";
type Which = "next" | "today";
const BALLS = ["a", "b", "c"];

/** "Tomorrow's", or "Monday's" when the next court day is after a weekend. */
function nextName(day: Date, now: Date) {
  return differenceInCalendarDays(day, now) === 1 ? "Tomorrow" : format(day, "EEEE");
}

function Row({ item, active }: { item: BriefingItem; active: boolean }) {
  const meta = [
    item.purpose && `for ${item.purpose.toLowerCase()}`,
    item.client_name && `client ${item.client_name}`,
  ].filter(Boolean);
  return (
    <li className="relative border-t border-line first:border-t-0">
      {active && (
        <span
          aria-hidden="true"
          className="absolute inset-x-[-6px] top-2 bottom-2 -rotate-[0.4deg] -skew-x-6 rounded-[3px] bg-highlight/85"
        />
      )}
      <Link
        to="/cases/$caseId"
        params={{ caseId: item.case_id }}
        aria-current={active ? "true" : undefined}
        className="relative flex min-h-16 items-center gap-3 py-2.5"
      >
        <span className="flex min-w-0 flex-1 flex-col">
          {item.case_number && (
            <span className="font-dots text-[13px] font-black">
              {shortCaseNo(item.case_number)}
            </span>
          )}
          <span className="truncate text-[17px] font-semibold">{item.title}</span>
          {meta.length > 0 && (
            <span className="truncate text-[13px] font-medium text-ink-dim">
              {meta.join(" · ")}
            </span>
          )}
        </span>
        {item.open_task_count > 0 && (
          <span className="flex shrink-0 items-center gap-0.5">
            {BALLS.slice(0, Math.min(item.open_task_count, 3)).map((k) => (
              <CricketBall key={k} size={16} />
            ))}
            <span className="sr-only">
              {item.open_task_count === 1 ? "1 open task" : `${item.open_task_count} open tasks`}
            </span>
          </span>
        )}
      </Link>
    </li>
  );
}

/**
 * The daily briefing (P2): "What do I have tomorrow?" The day's hearings as a typed board
 * clipped to a kraft clipboard, grouped by court hall, and read aloud by the phone with the
 * line being read swiped in highlighter. Read-only: nothing here changes the diary.
 */
export function BriefingView({
  briefing,
  which,
  onWhich,
  now,
  voiced = false,
}: {
  briefing: Briefing | undefined;
  which: Which;
  onWhich: (w: Which) => void;
  now: Date;
  /** Read with the server's natural voice instead of the phone's. */
  voiced?: boolean;
}) {
  const next = nextCourtDay(now);
  const [reading, setReading] = useState<string | null>(null);
  const stop = useRef<(() => void) | null>(null);
  const speech = voiced || canReadAloud();

  const halt = () => {
    stop.current?.();
    stop.current = null;
    setReading(null);
  };
  useEffect(() => () => stop.current?.(), []);

  const day = which === "today" ? now : next;
  const title = which === "today" ? "Today's" : `${nextName(next, now)}'s`;

  const read = () => {
    if (!briefing) return;
    if (reading) return halt();
    // Inside the tap: iOS only speaks from a user gesture.
    stop.current = (voiced ? readAloudVoiced : readAloud)(briefingScript(briefing), {
      onLine: setReading,
      onEnd: () => {
        stop.current = null;
        setReading(null);
      },
    });
    setReading("intro");
  };

  return (
    <main className="mx-auto max-w-md pt-[calc(env(safe-area-inset-top)+20px)] pb-56">
      <header className="flex min-h-11 items-center px-6">
        <p className="font-display text-[13px] tracking-[0.24em] text-ink-dim uppercase">
          {format(day, FULL)}
        </p>
      </header>

      <div className="relative mt-2 px-6 animate-lift-in">
        <h1 className="text-[46px] leading-[0.98] font-display tracking-[-0.02em]">
          {title} <br />
          board.
        </h1>
        <Scribble tilt={-6} className="absolute top-[58px] right-[26px]">
          hear it on the way ✦
        </Scribble>
        <p className="mt-2.5 text-base leading-[1.45]">
          {!briefing
            ? "Getting the board…"
            : briefing.total === 0
              ? "Nothing listed. Enjoy the quiet."
              : `${briefing.total === 1 ? "One hearing" : `${briefing.total} hearings`}, ${briefing.halls.length === 1 ? "in one hall" : `across ${briefing.halls.length} halls`}.`}
        </p>
      </div>

      <Segmented
        label="Which day"
        options={[
          { value: "next", label: nextName(next, now) },
          { value: "today", label: "Today" },
        ]}
        value={which}
        onChange={(w) => {
          halt();
          onWhich(w);
        }}
        className="mx-6 mt-4"
      />

      <section
        aria-label="Daily board"
        className="relative mx-[18px] mt-7 rounded-[28px] bg-kraft px-3.5 pt-8 pb-4"
      >
        <span
          aria-hidden="true"
          className="absolute -top-3 left-1/2 flex h-9 w-28 -translate-x-1/2 items-end justify-center rounded-[10px] bg-ink pb-1.5"
        >
          <span className="h-2 w-16 rounded-full bg-on-accent/30" />
        </span>
        <div className="rounded-[6px] bg-paper px-4 pt-4 pb-2 -rotate-[0.6deg]">
          <p className="font-dots text-[18px] leading-tight font-black tracking-[0.02em]">
            DAILY BOARD
          </p>
          <p className="border-b border-line pb-2 font-dots text-[12px] font-semibold">
            {causeListDate(isoDay(day))}
            {briefing && ` · ${briefing.total} ${briefing.total === 1 ? "MATTER" : "MATTERS"}`}
          </p>

          {briefing && briefing.total === 0 && (
            <p className="py-8 text-center font-hand text-[26px] font-bold text-ink-dim">
              Nothing listed.
            </p>
          )}

          {briefing?.halls.map((hall) => {
            const name = hall.court_hall ?? "No hall on record";
            return (
              <section key={`${name}-${hall.court_name}`} aria-label={name} className="pt-3">
                <h2 className="text-[21px] leading-tight font-display">{name}</h2>
                {hall.court_name && (
                  <p className="text-[12px] font-medium text-ink-dim">{hall.court_name}</p>
                )}
                <ol className="mt-1">
                  {hall.hearings.map((item) => (
                    <Row key={item.case_id} item={item} active={reading === rowKey(item)} />
                  ))}
                </ol>
              </section>
            );
          })}
        </div>
      </section>

      {briefing && briefing.total > 0 && (
        <div className="fixed inset-x-6 bottom-[calc(env(safe-area-inset-bottom)+98px)] z-20 mx-auto max-w-[calc(28rem-48px)]">
          {speech ? (
            <PrimaryButton onClick={read} className={cn("w-full", reading && "bg-capsule")}>
              {reading ? "Stop reading" : "Read it aloud"}
            </PrimaryButton>
          ) : (
            <p className="rounded-full bg-paper px-5 py-3 text-center text-[15px] font-medium text-ink-dim">
              Read aloud isn't available in this browser.
            </p>
          )}
        </div>
      )}
    </main>
  );
}

export function BriefingPage() {
  const [now] = useState(() => new Date());
  const [which, setWhich] = useState<Which>("next");
  const day = which === "today" ? now : nextCourtDay(now);
  const { data } = useBriefing(isoDay(day));
  const capabilities = useCapabilities();
  const workspace = useWorkspace();
  // A natural voice from the server when one is set up and the lawyer allows AI (the board
  // names clients); otherwise the phone's own voice.
  const voiced = Boolean(capabilities.data?.tts.configured && workspace.data?.ai_consent);
  return (
    <BriefingView briefing={data} which={which} onWhich={setWhich} now={now} voiced={voiced} />
  );
}

export const briefingDayName = (now: Date) => nextName(nextCourtDay(now), now);
