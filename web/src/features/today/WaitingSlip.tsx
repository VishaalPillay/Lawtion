import { Link } from "@tanstack/react-router";
import type { OutboxItem } from "@/lib/offline/db";

/**
 * Updates the lawyer spoke with no signal, waiting on the phone. Online, the first one opens
 * on the confirm card; offline, it just says they are safe and will wait.
 */
export function WaitingSlip({ items, online }: { items: OutboxItem[]; online: boolean }) {
  const first = items[0];
  if (!first) return null;
  const count = items.length === 1 ? "One update" : `${items.length} updates`;
  return (
    <section
      aria-label="Updates waiting on this phone"
      className="relative mt-4 flex items-center gap-3 rounded-[24px] border border-pill-line bg-raised py-3 pr-3 pl-5"
    >
      <span aria-hidden="true" className="absolute inset-y-4 left-0 w-1 rounded-full bg-ember" />
      <div className="min-w-0 flex-1">
        <p className="text-[16px] font-semibold">{count} waiting on this phone</p>
        <p className="text-[14px] leading-[1.4] font-medium text-ink-dim">
          {online
            ? items.length === 1
              ? "Spoken with no signal. Check it before it goes in the diary."
              : "Spoken with no signal. Check each one before it goes in the diary."
            : items.length === 1
              ? "No signal. It's safe here; check it when you're back online."
              : "No signal. They're safe here; check them when you're back online."}
        </p>
      </div>
      {online && (
        <Link
          to="/capture"
          search={{ outbox: first.id, ...(first.caseId ? { case: first.caseId } : {}) }}
          className="flex min-h-12 shrink-0 items-center rounded-full bg-ember px-4 text-[15px] font-semibold text-on-ember transition-transform duration-300 ease-spring active:scale-95"
        >
          Check now
        </Link>
      )}
    </section>
  );
}
