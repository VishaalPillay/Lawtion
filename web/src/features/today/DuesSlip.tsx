import { Link } from "@tanstack/react-router";
import { format, parseISO } from "date-fns";
import { ChevronRight } from "lucide-react";
import { rupees } from "@/features/capture/intent";
import type { Diary } from "@/features/diary/diary";
import { unpaidAppearances } from "@/features/money/money";

/**
 * Appearance fees still unpaid, oldest first: the in-app reminder (the 7 pm push sends the
 * same nudge to the phone). Each line opens its case, where Paid and Remind are one tap away.
 */
export function DuesSlip({ diary }: { diary: Diary }) {
  const unpaid = unpaidAppearances(diary);
  if (unpaid.length === 0) return null;
  const total = unpaid.reduce((sum, u) => sum + u.hearing.fee.amountPaise, 0);
  const shown = unpaid.slice(0, 3);
  return (
    <section
      aria-label="Fees not paid yet"
      className="relative mt-4 rounded-[24px] border border-pill-line bg-raised py-3 pr-3 pl-5"
    >
      <span aria-hidden="true" className="absolute inset-y-4 left-0 w-1 rounded-full bg-ember" />
      <p className="text-[16px] font-semibold">{rupees(total)} in fees not paid yet</p>
      <ul className="mt-1">
        {shown.map((u) => (
          <li key={u.hearing.id}>
            <Link
              to="/cases/$caseId"
              params={{ caseId: u.case.id }}
              className="flex min-h-12 items-center gap-3"
            >
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate text-[15px] font-medium">
                  {u.case.clientName || u.case.title} · {rupees(u.hearing.fee.amountPaise)}
                </span>
                <span className="text-[13px] font-medium text-ink-dim">
                  Hearing on {format(parseISO(u.hearing.date), "EEEE, d MMMM yyyy")}
                </span>
              </span>
              <ChevronRight aria-hidden="true" className="size-5 shrink-0 text-ink-dim" />
            </Link>
          </li>
        ))}
      </ul>
      {unpaid.length > shown.length && (
        <p className="pb-1 text-[13px] font-medium text-ink-dim">
          and {unpaid.length - shown.length} more
        </p>
      )}
    </section>
  );
}
