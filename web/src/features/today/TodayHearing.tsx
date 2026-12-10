import { Link } from "@tanstack/react-router";
import { format, parseISO } from "date-fns";
import { ArrowUpRight, Mic } from "lucide-react";
import type { ScheduledCase } from "@/features/diary/diary";

const FULL = "EEEE, d MMMM yyyy";

/**
 * Today's hearing, the one thing on Today set in ember, the colour of "yours to do". Your item
 * number in dot-matrix like the hall's display board (it scrambles in like one), the case, and
 * recording with the case already chosen.
 */
export function TodayHearing({ c }: { c: ScheduledCase }) {
  const date = format(parseISO(c.nextDate), FULL);
  return (
    <article
      aria-label={`${c.title}, today`}
      data-reveal
      className="relative overflow-hidden rounded-[32px] bg-ember p-5 text-on-ember"
    >
      <span
        aria-hidden="true"
        className="pointer-events-none absolute -right-3 -bottom-16 font-serif text-[220px] leading-none italic opacity-[0.08]"
      >
        §
      </span>
      <div className="relative flex items-start justify-between gap-3">
        <p className="pt-2 font-dots text-[15px] font-semibold uppercase">{c.courtHall} · today</p>
        <Link
          to="/cases/$caseId"
          params={{ caseId: c.id }}
          aria-label={`${c.title}, ${c.caseNumber}, ${date}`}
          className="flex size-11 shrink-0 items-center justify-center rounded-full border border-on-ember/25 transition-transform duration-300 ease-spring active:scale-90"
        >
          <ArrowUpRight aria-hidden="true" className="size-5" strokeWidth={2.2} />
        </Link>
      </div>

      <div className="relative mt-1 flex items-end gap-3">
        {c.item !== null ? (
          <>
            <span
              data-scramble={c.item}
              className="font-dots text-[112px] leading-[0.82] font-black tracking-[-0.04em]"
            >
              {c.item}
            </span>
            <span className="pb-2.5 text-[15px] leading-[1.15] font-semibold">
              your
              <br />
              item
            </span>
          </>
        ) : (
          <span className="font-dots text-[64px] leading-[0.9] font-black">{c.courtHall}</span>
        )}
      </div>

      <h3 className="relative mt-4 text-[28px] leading-[1.08] font-medium tracking-[-0.025em]">
        {c.title}
      </h3>
      <p className="relative mt-1.5 text-[15px] leading-[1.4] font-medium opacity-80">
        {c.caseNumber}
        {c.purpose ? ` · for ${c.purpose.toLowerCase()}` : ""}
        <br />
        {c.courtName}
        <br />
        {date}
      </p>

      <Link
        to="/capture"
        search={{ case: c.id }}
        aria-label={`Record the update for ${c.title}`}
        className="relative mt-5 flex h-14 items-center gap-3 rounded-full bg-on-ember pr-6 pl-1.5 text-[17px] font-medium text-ember transition-transform duration-300 ease-spring active:scale-96"
      >
        <span className="flex size-11 items-center justify-center rounded-full bg-ember text-on-ember">
          <Mic aria-hidden="true" className="size-5" strokeWidth={2.2} />
        </span>
        Record it after court
      </Link>
    </article>
  );
}
