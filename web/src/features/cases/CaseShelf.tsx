import { Link } from "@tanstack/react-router";
import { Scribble } from "@/components/law/Scribble";
import { type DiaryCase, daysUntil } from "@/features/diary/diary";
import { hearingDateLine, shortCaseNo, stampDay } from "@/features/diary/format";
import { cn } from "@/lib/utils";

/** Spine sizes and colours, cycled so the shelf looks lived in rather than generated. */
const SPINES = [
  { w: 58, h: 186, bg: "bg-manila", tilt: "" },
  { w: 56, h: 164, bg: "bg-parchment", tilt: "" },
  { w: 56, h: 160, bg: "bg-kraft", tilt: "" },
  { w: 58, h: 170, bg: "bg-manila", tilt: "rotate-2" },
  { w: 72, h: 192, bg: "bg-manila-deep", tilt: "" },
] as const;

const party = (title: string) => title.split(/\s+vs\.?\s+/i)[0]?.split(" ")[0] ?? title;

function tag(c: DiaryCase, now: Date) {
  const d = daysUntil(c, now);
  if (d === null || !c.nextDate) return "NO DATE";
  if (d < 0) return "PAST";
  return d === 1 ? "TMRW" : stampDay(c.nextDate, now);
}

/**
 * The case files as spines on a shelf, soonest first. The next one due is pulled half out
 * and tied with red tape, with a pen note saying when. Each spine opens its case.
 */
export function CaseShelf({ cases, now }: { cases: DiaryCase[]; now: Date }) {
  const first = cases[0];
  const firstIn = first ? daysUntil(first, now) : null;
  const pulled = firstIn !== null && firstIn >= 0 && firstIn <= 1 ? first : undefined;

  return (
    <section aria-label="Case files on the shelf" className="relative -mx-6 mt-1.5">
      {pulled && (
        <span aria-hidden="true" className="absolute top-0 left-7 z-10 flex items-start">
          <Scribble tilt={-8}>{firstIn === 0 ? "today!" : "tomorrow!"}</Scribble>
          <svg
            aria-hidden="true"
            viewBox="0 0 34 30"
            fill="none"
            className="mt-2 h-[30px] w-[34px] text-stamp"
          >
            <path
              d="M2 4 C 16 4, 26 12, 28 26"
              stroke="currentColor"
              strokeWidth={2}
              strokeLinecap="round"
            />
            <path
              d="M22 20 L 28 27 L 32 19"
              stroke="currentColor"
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </span>
      )}
      <div className="no-scrollbar overflow-x-auto">
        <div className="relative flex h-[236px] w-max min-w-full items-end px-[30px] pb-4">
          <span aria-hidden="true" className="absolute inset-x-0 bottom-0 h-4 rounded bg-shelf" />
          <span
            aria-hidden="true"
            className="absolute inset-x-0 bottom-[13px] h-[3px] bg-shelf-edge"
          />
          <ul className="relative flex items-end gap-1.5">
            {cases.map((c, i) => {
              const s = SPINES[i % SPINES.length] ?? SPINES[0];
              const isPulled = c === pulled;
              return (
                <li key={c.id} className="relative shrink-0">
                  <Link
                    to="/cases/$caseId"
                    params={{ caseId: c.id }}
                    aria-label={`${c.title}, ${c.caseNumber}, ${hearingDateLine(c.nextDate, now)}`}
                    className={cn(
                      "relative flex origin-bottom-left flex-col items-center overflow-hidden rounded-[6px_6px_3px_3px] pt-3",
                      s.bg,
                      isPulled ? "-translate-y-3.5 -rotate-5" : s.tilt,
                    )}
                    style={{ width: s.w, height: s.h }}
                  >
                    <span aria-hidden="true" className="h-2 w-[70%] rounded bg-on-manila-dim/22" />
                    <span
                      aria-hidden="true"
                      className="mt-2.5 flex max-h-[calc(100%-58px)] rotate-180 flex-col items-start gap-0.5 overflow-hidden rounded bg-paper px-1 py-2 [writing-mode:vertical-rl]"
                    >
                      <span className="font-dots text-[12px] leading-none font-black tracking-[0.02em]">
                        {shortCaseNo(c.caseNumber, true)}
                      </span>
                      <span className="text-[12px] leading-none font-semibold">
                        {party(c.title)}
                      </span>
                    </span>
                    {isPulled && (
                      <span
                        aria-hidden="true"
                        className="absolute inset-x-[-3px] bottom-[38px] h-2.5 rounded-[2px] bg-capsule"
                      />
                    )}
                    {i % SPINES.length === 4 && (
                      <span
                        aria-hidden="true"
                        className="absolute top-0 right-0 size-0 border-solid border-t-0 border-r-[16px] border-b-[16px] border-l-0 border-r-ground border-b-shelf border-l-transparent border-t-transparent"
                      />
                    )}
                    <span
                      aria-hidden="true"
                      className={cn(
                        "absolute bottom-2.5 flex h-5 items-center rounded-full bg-paper px-1.5 font-dots text-[11px] font-black",
                        isPulled && "text-stamp",
                      )}
                    >
                      {tag(c, now)}
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      </div>
    </section>
  );
}
