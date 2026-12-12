import { Link } from "@tanstack/react-router";
import { format, parseISO } from "date-fns";
import { ArrowRight, FolderOpen } from "lucide-react";
import type { ScheduledCase } from "@/features/diary/diary";
import { caseName } from "@/features/diary/format";
import { cn } from "@/lib/utils";

const FULL = "EEEE, d MMMM yyyy";

/** The display board's faint dot grid: the page's one dot texture, inside this one element. */
const DOTS = "radial-gradient(rgb(255 179 92 / .09) 1px, transparent 1.4px)";

/** "Hall 4" → "Hall" and "4", so the number can be set big like the board outside the hall. */
function splitHall(hall: string): { label: string; value: string } {
  if (!hall.trim()) return { label: "Hall", value: "–" };
  const m = /^(.*?)\s*(\d+[A-Z]?)$/i.exec(hall.trim());
  return m?.[1] && m[2] ? { label: m[1], value: m[2] } : { label: "Court", value: hall };
}

function Cell({ label, value, className }: { label: string; value: string; className?: string }) {
  return (
    <span className={cn("flex min-w-0 flex-col", className)}>
      <span className="text-[13px] leading-none font-medium text-ink-dim">{label}</span>
      <span
        data-scramble={value}
        className="mt-1.5 truncate font-dots text-[34px] leading-[0.9] font-black tracking-[-0.03em] text-led"
      >
        {value}
      </span>
    </span>
  );
}

/**
 * The next hearing, set like the display board outside a court hall: the day, the hall and
 * the item in amber dot-matrix, then the case and its full date in plain words. Tapping it
 * opens the case. `more` is how many other hearings that day has. With nothing listed it says
 * so and points to the case files.
 */
export function NextBoard({
  c,
  more = 0,
  className,
}: {
  c: ScheduledCase | undefined;
  more?: number;
  className?: string;
}) {
  const frame = cn(
    "relative block overflow-hidden rounded-[26px] border border-pill-line bg-ground/70 p-4 backdrop-blur-[14px]",
    className,
  );
  if (!c) {
    return (
      <Link to="/cases" className={cn(frame, "flex items-center gap-3")}>
        <span className="min-w-0 flex-1 text-[18px] leading-[1.3] font-medium">
          Your diary is clear.
        </span>
        <FolderOpen aria-hidden="true" className="size-6 shrink-0 text-ink-dim" />
      </Link>
    );
  }
  const date = parseISO(c.nextDate);
  const full = format(date, FULL);
  const hall = splitHall(c.courtHall);
  const at = [c.courtHall, c.item ? `item ${c.item}` : ""].filter(Boolean).join(", ");
  const note = [c.purpose && `For ${c.purpose.toLowerCase()}`, more > 0 && `${more} more that day`]
    .filter(Boolean)
    .join(" · ");
  return (
    <Link
      to="/cases/$caseId"
      params={{ caseId: c.id }}
      aria-label={[caseName(c), full, at].filter(Boolean).join(", ")}
      className={cn(
        frame,
        "group transition-transform duration-300 ease-spring active:scale-[0.98]",
      )}
    >
      <span
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{ backgroundImage: DOTS, backgroundSize: "6px 6px" }}
      />
      <span aria-hidden="true" className="relative grid grid-cols-[1.1fr_1fr_1fr] gap-3">
        <Cell label={format(date, "EEE")} value={format(date, "d")} />
        <Cell label={hall.label} value={hall.value} />
        <Cell label="Item" value={c.item ? String(c.item) : "–"} />
      </span>
      <span className="relative mt-3.5 flex items-center gap-3 border-t border-line pt-3">
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-[19px] leading-[1.25] font-medium tracking-[-0.01em]">
            {c.title}
          </span>
          <span className="text-[14px] leading-[1.4] font-medium text-ink-dim">
            {full}
            {note && <span className="block">{note}</span>}
          </span>
        </span>
        <ArrowRight
          aria-hidden="true"
          className="size-5 shrink-0 text-ink-dim transition-transform duration-300 ease-spring group-active:translate-x-1"
        />
      </span>
    </Link>
  );
}
