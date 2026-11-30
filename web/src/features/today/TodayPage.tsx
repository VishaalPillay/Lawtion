import { Link } from "@tanstack/react-router";
import { format } from "date-fns";
import { Settings, Volume2 } from "lucide-react";
import { useState } from "react";
import { Scribble } from "@/components/law/Scribble";
import { briefingDayName } from "@/features/briefing/BriefingPage";
import { buildAgenda, type Diary, type ScheduledCase, useDiary } from "@/features/diary/diary";
import { InstallCard } from "@/features/settings/InstallApp";
import { yourCourtCount } from "@/features/tasks/tasks";
import type { OutboxItem } from "@/lib/offline/db";
import { useOnline } from "@/lib/offline/network";
import { useOutbox } from "@/lib/offline/outbox";
import { CauseListBoard } from "./CauseListBoard";
import { HearingTicket } from "./HearingTicket";
import { WaitingSlip } from "./WaitingSlip";

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const FULL = "EEEE, d MMMM yyyy";

function where(c: ScheduledCase) {
  return c.item ? `${c.courtHall}, item ${c.item}` : c.courtHall;
}

/**
 * Today (home), law edition on Style 2 Calm. A big "Court's in session." headline, the cause
 * list pinned on the notice board with the lawyer's own item circled, a sticky note for the
 * tasks in their court, and the week's hearings as a rail of boarding-pass tickets.
 */
export function TodayView({
  diary,
  now,
  waiting = [],
  online = true,
}: {
  diary: Diary;
  now: Date;
  /** Updates kept on this phone while offline, waiting to be checked. */
  waiting?: OutboxItem[];
  online?: boolean;
}) {
  const agenda = buildAgenda(diary.cases, now);
  const today = agenda.today.flatMap((g) => g.cases);
  const next = agenda.next?.groups.flatMap((g) => g.cases) ?? [];
  const tickets = [...today, ...next, ...agenda.later];
  const focus = today[0] ?? next[0];
  const inSession = today.length > 0;

  const summary = focus
    ? inSession
      ? today.length === 1
        ? `One hearing today: ${where(focus)}. Record it the moment you walk out.`
        : `${today.length} hearings today, first in ${where(focus)}. Record each one as you walk out.`
      : `Nothing listed today. Next up ${format(agenda.next?.date ?? now, FULL)}: ${plural(next.length, "hearing", "hearings")}, first in ${where(focus)}.`
    : "Nothing listed in the coming week. Add a case to fill the board.";

  return (
    <main className="mx-auto max-w-md pt-[calc(env(safe-area-inset-top)+20px)] pb-36">
      <header className="flex min-h-11 items-center justify-between gap-4 px-6">
        <p className="font-display text-[13px] tracking-[0.24em] text-ink-dim uppercase">
          {format(now, FULL)}
        </p>
        <Link
          to="/settings"
          aria-label="Settings"
          className="flex size-11 items-center justify-center rounded-full border border-line bg-pill text-ink backdrop-blur-[18px]"
        >
          <Settings aria-hidden="true" className="size-5" />
        </Link>
      </header>

      <div className="relative mt-2 px-6 animate-lift-in">
        <h1 className="text-[46px] leading-[0.98] font-display tracking-[-0.02em]">
          {inSession ? "Court's in" : "Court's out"} <br />
          {inSession ? "session." : "today."}
        </h1>
        <Scribble tilt={-6} className="absolute top-1.5 right-[26px]">
          {inSession ? "all rise ✦" : "recess ✦"}
        </Scribble>
        <p className="mt-2.5 text-base leading-[1.45]">{summary}</p>
        {diary.demo && (
          <p className="mt-1 text-[15px] leading-[1.45] font-medium text-ink-dim">
            Demo diary. The cases are fictional.
          </p>
        )}
        {diary.savedAt && (
          <p role="status" className="mt-1 text-[15px] leading-[1.45] font-semibold text-caution">
            Offline. Showing your diary as it was at{" "}
            {format(new Date(diary.savedAt), "h:mm a, d MMMM")}.
          </p>
        )}
        <Link
          to="/briefing"
          className="mt-3 inline-flex min-h-11 items-center gap-2 rounded-full border border-line bg-pill py-2 pr-4 pl-3 text-[15px] font-semibold backdrop-blur-[18px]"
        >
          <Volume2 aria-hidden="true" className="size-[18px]" />
          Hear{" "}
          {briefingDayName(now).toLowerCase() === "tomorrow" ? "tomorrow" : briefingDayName(now)}'s
          board
        </Link>
      </div>

      <WaitingSlip items={waiting} online={online} />
      <InstallCard />

      {focus ? (
        <CauseListBoard focus={focus} now={now} yourCourt={yourCourtCount(diary)} />
      ) : (
        <Link
          to="/cases"
          className="mx-[18px] mt-4 flex min-h-32 items-center justify-center rounded-[28px] bg-manila-deep px-6 text-center font-hand text-[26px] font-bold"
        >
          The board is empty. File a case →
        </Link>
      )}

      {tickets.length > 0 && (
        <section aria-labelledby="tickets-title" className="mt-5">
          <div className="flex items-baseline justify-between px-6">
            <h2 id="tickets-title" className="text-[21px] font-display">
              Your tickets
            </h2>
            {tickets.length > 1 && (
              <span aria-hidden="true" className="text-[15px] font-medium text-ink-dim">
                {tickets.length - 1} more →
              </span>
            )}
          </div>
          <ul className="no-scrollbar mt-2.5 flex snap-x snap-mandatory scroll-px-6 gap-3 overflow-x-auto px-6 pb-1">
            {tickets.map((c) => (
              <li key={c.id} className="snap-start">
                <HearingTicket c={c} now={now} canRecord={today.includes(c)} />
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}

export function TodayPage() {
  const { data } = useDiary();
  const waiting = useOutbox();
  const online = useOnline();
  const [now] = useState(() => new Date());
  if (!data) return null;
  return <TodayView diary={data} now={now} waiting={waiting} online={online} />;
}
