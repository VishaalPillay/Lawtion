import { Link } from "@tanstack/react-router";
import { format, parseISO } from "date-fns";
import { Mic } from "lucide-react";
import { Stamp } from "@/components/law/Stamp";
import type { ScheduledCase } from "@/features/diary/diary";
import { shortCaseNo, stampDay } from "@/features/diary/format";

/**
 * A hearing as a boarding pass: Corridor → Hall 4, the case, a perforated stub with the item
 * number. Today's tickets carry the record button on the stub.
 */
export function HearingTicket({
  c,
  now,
  canRecord,
}: {
  c: ScheduledCase;
  now: Date;
  canRecord: boolean;
}) {
  return (
    <article className="relative flex h-[156px] w-[312px] shrink-0 snap-start rounded-[22px] bg-manila">
      <Link
        to="/cases/$caseId"
        params={{ caseId: c.id }}
        aria-label={`${c.title}, ${c.caseNumber}, ${c.courtHall}, ${format(parseISO(c.nextDate), "EEEE, d MMMM yyyy")}`}
        className="relative flex min-w-0 flex-1 flex-col py-3 pr-3 pl-[18px]"
      >
        <span className="text-[12px] font-semibold tracking-[0.04em] text-on-manila-dim">
          CORRIDOR → {c.courtHall.toUpperCase()}
        </span>
        <span className="mt-0.5 text-[38px] leading-none font-display tracking-[-0.015em]">
          {c.courtHall}
        </span>
        <span className="mt-1.5 truncate text-[17px] font-semibold">{c.title}</span>
        <span className="truncate text-[12px] font-medium text-on-manila-dim">
          {shortCaseNo(c.caseNumber)}
          {c.purpose ? ` · for ${c.purpose.toLowerCase()}` : ""}
        </span>
        <span className="truncate text-[12px] font-semibold">
          {format(parseISO(c.nextDate), "EEEE, d MMMM yyyy")}
        </span>
        <Stamp tilt={-9} className="absolute top-3 right-2">
          {stampDay(c.nextDate, now)}
        </Stamp>
      </Link>

      <div
        aria-hidden="true"
        className="relative w-0 border-l-2 border-dashed border-on-manila-dim/35 my-4"
      >
        <span className="absolute -top-[26px] -left-[11px] size-5 rounded-full bg-ground" />
        <span className="absolute -bottom-[26px] -left-[11px] size-5 rounded-full bg-ground" />
      </div>

      <div className="flex w-[86px] flex-col items-center justify-between py-3.5">
        <span className="flex flex-col items-center">
          <span className="text-[11px] font-semibold text-on-manila-dim">ITEM</span>
          <span className="font-dots text-[36px] leading-[0.9] font-black">
            {c.item ? String(c.item).padStart(2, "0") : "—"}
          </span>
        </span>
        {canRecord ? (
          <Link
            to="/capture"
            search={{ case: c.id }}
            aria-label={`Record the update for ${c.title}`}
            className="flex size-12 items-center justify-center rounded-full bg-accent text-on-accent transition-transform duration-300 ease-spring active:scale-96"
          >
            <Mic aria-hidden="true" className="size-5" />
          </Link>
        ) : (
          <span aria-hidden="true" className="font-dots text-[13px] font-black text-on-manila-dim">
            {format(parseISO(c.nextDate), "d MMM").toUpperCase()}
          </span>
        )}
      </div>
    </article>
  );
}
