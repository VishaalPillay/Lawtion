import { Link } from "@tanstack/react-router";
import { format, parseISO } from "date-fns";
import { ArrowRight } from "lucide-react";
import { dayLabel, type ScheduledCase } from "@/features/diary/diary";

const FULL = "EEEE, d MMMM yyyy";

function where(c: ScheduledCase) {
  const at = c.item ? `${c.courtHall}, item ${c.item}` : c.courtHall;
  return c.purpose ? `${at} · ${c.purpose.toLowerCase()}` : at;
}

/** Hearings after today, one block per court day: the date as a big dot-matrix day number. */
export function ComingUp({ cases, now }: { cases: ScheduledCase[]; now: Date }) {
  const days = new Map<string, ScheduledCase[]>();
  for (const c of cases) days.set(c.nextDate, [...(days.get(c.nextDate) ?? []), c]);

  return (
    <section aria-labelledby="coming-title" className="mt-14">
      <div data-reveal className="flex items-baseline justify-between">
        <h2 id="coming-title" className="text-[30px] leading-[1.1] font-light tracking-[-0.03em]">
          coming up
        </h2>
        <span className="text-[15px] font-medium text-ink-dim">
          {cases.length === 1 ? "1 hearing" : `${cases.length} hearings`}
        </span>
      </div>
      <ol className="mt-3">
        {[...days].map(([iso, list]) => {
          const date = parseISO(iso);
          const label = dayLabel(date, now);
          return (
            <li
              key={iso}
              data-reveal
              className="grid grid-cols-[64px_minmax(0,1fr)] gap-x-4 border-t border-line pt-4 pb-3"
            >
              <span aria-hidden="true" className="flex flex-col font-dots">
                <span className="text-[13px] font-semibold text-ink-dim uppercase">
                  {format(date, "EEE")}
                </span>
                <span className="text-[46px] leading-[0.9] font-black">{format(date, "dd")}</span>
              </span>
              <div className="min-w-0">
                <p className="text-[15px] leading-[1.4] font-medium text-ink-dim">
                  {format(date, FULL)}
                  {label === "Tomorrow" ? " · tomorrow" : ""}
                </p>
                <ul>
                  {list.map((c) => (
                    <li key={c.id}>
                      <Link
                        to="/cases/$caseId"
                        params={{ caseId: c.id }}
                        aria-label={`${c.title}, ${c.caseNumber}, ${format(date, FULL)}, ${where(c)}`}
                        className="group flex min-h-14 items-center gap-3 py-1.5"
                      >
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[18px] leading-[1.3] font-medium tracking-[-0.01em]">
                            {c.title}
                          </span>
                          <span className="block text-[14px] leading-[1.35] font-medium text-ink-dim">
                            {where(c)}
                          </span>
                        </span>
                        <ArrowRight
                          aria-hidden="true"
                          className="size-5 shrink-0 text-ink-dim transition-transform duration-300 ease-spring group-hover:translate-x-1 group-active:translate-x-1"
                        />
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
