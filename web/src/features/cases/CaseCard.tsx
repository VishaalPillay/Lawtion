import { Link, useNavigate } from "@tanstack/react-router";
import { differenceInCalendarDays, format, parseISO, startOfDay } from "date-fns";
import type { DiaryCase } from "@/features/diary/diary";
import { caseName, hearingDateLine, outcomeStamp, shortCaseNo } from "@/features/diary/format";
import { cn } from "@/lib/utils";
import { openFile } from "./openFile";
import { DateStamp, FileBoard, OutcomeStamp, PenLine, Printed, Tape, wobble } from "./paper";

const FULL = "EEEE, d MMMM yyyy";

/** True when the hearing is today or later: the first such file is tied in red tape. */
export function isDue(c: DiaryCase, now: Date) {
  return (
    c.nextDate !== null && differenceInCalendarDays(parseISO(c.nextDate), startOfDay(now)) >= 0
  );
}

/** "Ramesh vs Suresh" → ["Ramesh", "Suresh"]. A title without a "vs" stays whole. */
export function parties(title: string): [string, string | null] {
  const m = /^(.*?)\s+(?:vs?\.?|versus)\s+(.+)$/i.exec(title.trim());
  return m?.[1] && m[2] ? [m[1], m[2]] : [title, null];
}

/** The lawyer's pencil note beside the date: how far off the hearing is. */
function pencilNote(days: number | null): string | null {
  if (days === null) return null;
  if (days === 0) return "today";
  if (days === 1) return "tomorrow";
  if (days < 0) return "was last listed";
  return `in ${days} days`;
}

/**
 * A case file the way it sits in an advocate's chamber: a buff file board tied with cotton
 * tape, the case written on its printed cover in blue-black pen, the last outcome stamped in
 * red, the next date stamped in full (weekday and year, always), the hall and purpose
 * pencilled in. Files with more hearings are thicker. The next one due is tied in red tape;
 * a hearing today or tomorrow has a paper flag pushed in behind the cover.
 * The Cases deck and the register below it are both made of these.
 */
export function CaseCard({
  c,
  now,
  ember = false,
  deck = false,
  className,
}: {
  c: DiaryCase;
  now: Date;
  ember?: boolean;
  /** In the deck, the file turns in 3D as it scrolls (see CaseDeck). */
  deck?: boolean;
  className?: string;
}) {
  const navigate = useNavigate();
  const date = c.nextDate ? parseISO(c.nextDate) : null;
  const days = date ? differenceInCalendarDays(date, startOfDay(now)) : null;
  const outcome = outcomeStamp(c.history[0]?.outcome);
  const [petitioner, respondent] = parties(c.title);
  const where = [
    c.courtHall,
    c.item ? `item ${c.item}` : null,
    c.purpose && `for ${c.purpose.toLowerCase()}`,
  ]
    .filter(Boolean)
    .join(" · ");
  const note = pencilNote(days);
  const flag =
    days === 0
      ? { text: "today", red: true }
      : days === 1
        ? { text: "tomorrow", red: false }
        : null;

  return (
    <Link
      to="/cases/$caseId"
      params={{ caseId: c.id }}
      aria-label={`${caseName(c)}, ${hearingDateLine(c.nextDate, now)}`}
      data-card={deck || undefined}
      onClick={(e) => {
        // A plain tap opens the bundle on the desk first; a modified click (new tab) and
        // reduced motion go straight to the page.
        if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
        const go = () => void navigate({ to: "/cases/$caseId", params: { caseId: c.id } });
        if (openFile(e.currentTarget, shortCaseNo(c.caseNumber), go)) e.preventDefault();
      }}
      className={cn(
        "block h-full rounded-[8px] transition-transform duration-300 ease-spring focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink active:scale-[0.985]",
        deck && "will-change-transform",
        className,
      )}
    >
      <FileBoard
        id={c.id}
        sheets={1 + Math.min(c.history.length, 4)}
        flag={flag}
        className="h-full"
        coverClassName="pt-4 pr-5 pb-5 pl-7"
      >
        <span className="flex flex-col gap-1 pr-24">
          <Printed>In the court of</Printed>
          <span className="truncate font-pen text-[15px] leading-tight font-bold text-pen">
            {c.courtName || " "}
          </span>
        </span>
        <OutcomeStamp tilt={-12 + wobble(c.id, 1) * 16} className="absolute top-4 right-3.5 z-[3]">
          {outcome}
        </OutcomeStamp>

        <span className="mt-3 flex items-baseline gap-2">
          <Printed>No.</Printed>
          {c.caseNumber ? (
            <span className="font-pen text-[29px] leading-none font-bold tracking-[-0.01em] text-pen">
              {shortCaseNo(c.caseNumber)}
            </span>
          ) : (
            <span className="font-pen text-[17px] leading-none text-pencil">no number yet</span>
          )}
        </span>

        <span className="mt-3.5 flex flex-col">
          <PenLine size="lg" label={respondent ? "Petitioner" : undefined}>
            {petitioner}
          </PenLine>
          {respondent && (
            <>
              <Printed className="my-1.5 self-center text-[9px]">— Versus —</Printed>
              <PenLine size="lg" label="Respondent">
                {respondent}
              </PenLine>
            </>
          )}
        </span>

        <span aria-hidden="true" className="min-h-4 flex-1" />
        <Tape red={ember} knotAt={0.8 + wobble(c.id, 2) * 0.08} />

        <span aria-hidden="true" className="mt-5 flex items-end justify-between gap-2">
          <DateStamp
            label={days !== null && days < 0 ? "Last listed" : "Next date"}
            weekday={date ? format(date, "EEEE") : undefined}
            date={date ? format(date, "d MMMM yyyy") : "No date listed"}
          />
          {note && (
            <span
              className={cn(
                "mb-1 font-pen text-[17px] leading-none text-pencil",
                days === 0 && "font-bold text-stamp-ink",
              )}
              style={{ transform: `rotate(${-4 + wobble(c.id, 5) * 3}deg)` }}
            >
              {note}
            </span>
          )}
        </span>
        <span className="sr-only">
          Next hearing: {date ? format(date, FULL) : "No date listed"}.
        </span>

        {where && (
          <span className="mt-2.5 truncate font-pen text-[15px] leading-tight text-pencil">
            {where}
          </span>
        )}
        <span className="mt-2 flex items-baseline gap-2">
          <Printed className="shrink-0">Client</Printed>
          <span className="min-w-0 truncate font-pen text-[15px] leading-tight font-bold text-pen">
            {[c.clientName, c.category || c.allegations.join(", ")].filter(Boolean).join(" · ") ||
              " "}
          </span>
        </span>
        <span className="sr-only">Last outcome: {outcome}</span>
      </FileBoard>
    </Link>
  );
}
