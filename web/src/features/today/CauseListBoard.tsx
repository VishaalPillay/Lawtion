import { Link } from "@tanstack/react-router";
import { parseISO } from "date-fns";
import { CricketBall } from "@/components/law/CricketBall";
import { Scribble, ScribbleArrow } from "@/components/law/Scribble";
import { dayLabel, type ScheduledCase } from "@/features/diary/diary";
import { causeListDate, shortCaseNo } from "@/features/diary/format";

const TYPES = ["O.S.", "A.S.", "E.P.", "I.A.", "W.P.", "C.M.A."];
const ROWS = 6;
const MINE_AT = 3;

/** Someone else's matter on the list: a made-up number and two redacted bars, never a name. */
function OtherRow({ item, row }: { item: number | null; row: number }) {
  // Vary by row too: with no item number on record every filler row would otherwise match.
  const seed = (item ?? 0) * 37 + row * 101 + 11;
  return (
    <li aria-hidden="true" className="flex h-6 items-center gap-2 text-[11px]">
      <span className="w-5 font-dots text-[13px] font-black text-ink-faint">
        {item === null ? "··" : String(item).padStart(2, "0")}
      </span>
      <span className="font-dots font-semibold text-ink-faint">
        {`${TYPES[seed % TYPES.length]}${((seed * 53) % 900) + 10}/${22 + (seed % 4)}`}
      </span>
      <span className="h-1.5 rounded-full bg-ink/14" style={{ width: 38 + (seed % 26) }} />
      <span className="h-1.5 rounded-full bg-ink/14" style={{ width: 30 + ((seed * 7) % 30) }} />
    </li>
  );
}

/**
 * Today's hero: the printed cause list pinned on the court notice board, the way a lawyer
 * finds their item. Everyone else's matters are redacted; the lawyer's own line is swiped
 * with highlighter and circled in pen. A sticky note says whose court the ball is in.
 * The item number is only ever the one in the diary: unknown stays "--", never guessed.
 */
export function CauseListBoard({
  focus,
  now,
  yourCourt,
}: {
  focus: ScheduledCase;
  now: Date;
  yourCourt: number;
}) {
  const n = focus.item;
  const first = n === null ? null : Math.max(1, n - MINE_AT);
  const rows = Array.from({ length: ROWS }, (_, i) => (first === null ? null : first + i));
  const mineAt = n === null || first === null ? MINE_AT : n - first;
  const when = dayLabel(parseISO(focus.nextDate), now);

  return (
    <section
      aria-label="Cause list, pinned on the notice board"
      className="relative mx-[18px] mt-4 h-[262px] rounded-[28px] bg-manila-deep"
      style={{
        backgroundImage: "radial-gradient(circle, rgb(90 74 42 / 0.32) 1.6px, transparent 1.7px)",
        backgroundSize: "8px 8px",
      }}
    >
      <div className="absolute top-[18px] left-3.5 w-[min(268px,72%)] -rotate-[2.2deg] rounded-[4px] bg-paper px-3.5 pt-4 pb-3">
        <span
          aria-hidden="true"
          className="absolute -top-[7px] left-1/2 -ml-2 size-4 rounded-full bg-capsule"
        />
        <span
          aria-hidden="true"
          className="absolute -top-1 left-1/2 -ml-[5px] size-[5px] rounded-full bg-white/70"
        />
        <p className="font-dots text-[18px] leading-tight font-black tracking-[0.02em]">
          CAUSE LIST
        </p>
        <p className="font-dots text-[12px] font-semibold">
          {causeListDate(focus.nextDate)} · {focus.courtHall.toUpperCase()}
        </p>
        <p className="mt-0.5 truncate border-b border-line pb-1.5 text-[10.5px] font-medium text-ink-dim">
          {focus.courtName}
        </p>
        <ol className="mt-0.5">
          {rows.map((item, i) =>
            i === mineAt ? (
              <li key="mine" className="relative flex h-6 items-center gap-2 text-[11px]">
                <span className="relative w-5 font-dots text-[13px] font-black">
                  {n === null ? "--" : String(n).padStart(2, "0")}
                  <svg
                    aria-hidden="true"
                    viewBox="0 0 38 28"
                    className="absolute -top-[6px] -left-[9px] h-7 w-[38px]"
                  >
                    <ellipse
                      cx="19"
                      cy="14"
                      rx="16"
                      ry="11"
                      fill="none"
                      stroke="var(--color-stamp)"
                      strokeWidth={2.2}
                      transform="rotate(-8 19 14)"
                    />
                  </svg>
                </span>
                <span
                  aria-hidden="true"
                  className="absolute top-1 right-[-4px] left-6 h-4 -rotate-[0.6deg] -skew-x-12 rounded-[2px] bg-highlight/85"
                />
                <span className="relative truncate font-bold">
                  {shortCaseNo(focus.caseNumber)} · {focus.title.toUpperCase()}
                </span>
              </li>
            ) : (
              <OtherRow key={item ?? `blank-${i}`} item={item} row={i} />
            ),
          )}
        </ol>
      </div>

      <Link
        to="/tasks"
        className="absolute top-3 right-2.5 flex size-[104px] rotate-[5deg] flex-col justify-between rounded-[2px_2px_14px_2px] bg-highlight px-2.5 pt-3 pb-2.5"
      >
        <span className="font-hand text-[20px] leading-[1.05] font-bold">
          {yourCourt > 0 ? `Ball's in your court: ${yourCourt}` : "Ball's in their court."}
        </span>
        <CricketBall size={22} className="self-end" />
      </Link>

      <ScribbleArrow variant="up-left" className="absolute right-10 bottom-[46px] text-ink" />
      <Scribble tilt={-6} className="absolute right-3 bottom-[18px] text-[24px] text-ink">
        {when === "Today" ? "you're up!" : `up ${when.toLowerCase()}!`}
      </Scribble>
    </section>
  );
}
