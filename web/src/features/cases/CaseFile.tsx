import { Link } from "@tanstack/react-router";
import { Stamp } from "@/components/law/Stamp";
import type { DiaryCase } from "@/features/diary/diary";
import { hearingDateLine, outcomeStamp, shortCaseNo } from "@/features/diary/format";

/**
 * A case as a manila file: the case number on the folder tab, the next hearing in full, and
 * the last outcome stamped on the cover ("Filed" until a hearing is recorded).
 */
export function CaseFile({ c, now, index }: { c: DiaryCase; now: Date; index: number }) {
  const odd = index % 2 === 1;
  const meta = [
    c.courtHall,
    c.item ? `item ${c.item}` : null,
    c.purpose && `for ${c.purpose.toLowerCase()}`,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <li className="relative pt-4">
      <Link to="/cases/$caseId" params={{ caseId: c.id }} className="block">
        <span className="absolute top-0 left-0 flex h-5 items-center rounded-t-xl bg-manila-deep px-3.5 font-dots text-[13px] font-black">
          {shortCaseNo(c.caseNumber)}
        </span>
        <span className="relative flex min-h-[104px] flex-col rounded-[0_20px_20px_20px] bg-manila px-4 pt-3.5 pb-4">
          <span className="pr-28 text-lg leading-snug font-semibold">{c.title}</span>
          <span className="mt-0.5 text-sm font-medium text-on-manila-dim">{meta}</span>
          <span className="mt-2 text-sm font-semibold">{hearingDateLine(c.nextDate, now)}</span>
          <span aria-hidden="true" className="absolute top-4 right-3.5">
            <Stamp tilt={odd ? 6 : -8} className="opacity-90">
              {outcomeStamp(c.history[0]?.outcome)}
            </Stamp>
          </span>
          <span className="sr-only">Last outcome: {outcomeStamp(c.history[0]?.outcome)}</span>
        </span>
      </Link>
    </li>
  );
}
