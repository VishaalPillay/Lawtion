import { Link } from "@tanstack/react-router";
import {
  addDays,
  addWeeks,
  differenceInCalendarDays,
  format,
  isSameDay,
  parseISO,
  startOfDay,
  startOfWeek,
} from "date-fns";
import { ArrowRight, ChevronLeft, ChevronRight } from "lucide-react";
import { useLayoutEffect, useRef, useState } from "react";
import type { DiaryCase, ScheduledCase } from "@/features/diary/diary";
import { gsap, reducedMotion } from "@/lib/gsap";
import { cn } from "@/lib/utils";
import { TodayHearing } from "./TodayHearing";

const FULL = "EEEE, d MMMM yyyy";
const ISO = "yyyy-MM-dd";
const monday = (d: Date) => startOfWeek(d, { weekStartsOn: 1 });

const isScheduled = (c: DiaryCase): c is ScheduledCase => c.nextDate !== null;

function where(c: ScheduledCase) {
  return c.purpose ? `${c.courtHall} · for ${c.purpose.toLowerCase()}` : c.courtHall;
}

const hearings = (n: number) => (n === 1 ? "1 hearing" : `${n} hearings`);

/** One hearing on a later day: its item number in amber like the hall's board, then the case. */
function HearingRow({ c, date }: { c: ScheduledCase; date: string }) {
  return (
    <li className="border-t border-line first:border-t-0">
      <Link
        to="/cases/$caseId"
        params={{ caseId: c.id }}
        aria-label={`${c.title}, ${c.caseNumber}, ${date}, ${c.courtHall}${c.item ? `, item ${c.item}` : ""}`}
        className="group grid min-h-[72px] grid-cols-[56px_minmax(0,1fr)_auto] items-center gap-3 py-2"
      >
        <span aria-hidden="true" className="flex flex-col">
          <span className="text-[12px] leading-none font-medium text-ink-dim">Item</span>
          <span className="mt-1 font-dots text-[28px] leading-[0.9] font-black text-led">
            {c.item ?? "–"}
          </span>
        </span>
        <span className="min-w-0">
          <span className="block truncate text-[18px] leading-[1.3] font-medium tracking-[-0.01em]">
            {c.title}
          </span>
          <span className="block text-[14px] leading-[1.35] font-medium text-ink-dim">
            {where(c)}
          </span>
        </span>
        <ArrowRight
          aria-hidden="true"
          className="size-5 shrink-0 text-ink-dim transition-transform duration-300 ease-spring group-active:translate-x-1"
        />
      </Link>
    </li>
  );
}

/**
 * The week at a glance, Monday to Sunday: an ember dot under each court day (one per
 * hearing, up to three), today ringed. Tap a day for its hearings underneath; today's come
 * as ember cards with recording one tap away. The arrows (or a swipe) move a week at a time;
 * the strip never goes back before this week, since the diary only knows dates ahead.
 */
export function WeekStrip({ cases, now }: { cases: DiaryCase[]; now: Date }) {
  const today = startOfDay(now);
  const byDay = new Map<string, ScheduledCase[]>();
  {
    const sorted = cases
      .filter(isScheduled)
      .filter((c) => differenceInCalendarDays(parseISO(c.nextDate), today) >= 0)
      .sort(
        (a, b) =>
          a.nextDate.localeCompare(b.nextDate) ||
          a.courtHall.localeCompare(b.courtHall) ||
          (a.item ?? 999) - (b.item ?? 999),
      );
    for (const c of sorted) byDay.set(c.nextDate, [...(byDay.get(c.nextDate) ?? []), c]);
  }
  const first = [...byDay.keys()][0];

  // Today if anything is listed today, otherwise the next court day.
  const [selected, setSelected] = useState<Date>(() =>
    byDay.has(format(today, ISO)) || !first ? today : parseISO(first),
  );
  const week = monday(selected);
  const days = Array.from({ length: 7 }, (_, i) => addDays(week, i));
  const atStart = !(week > monday(today));
  const list = byDay.get(format(selected, ISO)) ?? [];
  const isToday = isSameDay(selected, today);
  const full = format(selected, FULL);
  const nextAfter = [...byDay.keys()].find((iso) => parseISO(iso) > addDays(week, 6));
  const weekHasAny = days.some((d) => byDay.has(format(d, ISO)));

  const strip = useRef<HTMLFieldSetElement>(null);
  const shown = useRef<HTMLDivElement>(null);
  /** Set by a tap: which way the week moved (-1, 0, 1), so the next render can animate it. */
  const moved = useRef<number | null>(null);

  /** Go to a day (and its week), sliding the strip the way time moves. */
  const pick = (day: Date) => {
    if (day < today) return;
    moved.current = Math.sign(monday(day).getTime() - week.getTime());
    setSelected(day);
  };
  const shift = (weeks: number) => {
    const target = addWeeks(week, weeks);
    if (target < monday(today)) return;
    // Land on the first court day of that week, or its first day still ahead.
    const court = Array.from({ length: 7 }, (_, i) => addDays(target, i)).find(
      (d) => d >= today && byDay.has(format(d, ISO)),
    );
    pick(court ?? new Date(Math.max(target.getTime(), today.getTime())));
  };

  useLayoutEffect(() => {
    const dir = moved.current;
    moved.current = null;
    if (dir === null || reducedMotion()) return;
    if (dir !== 0 && strip.current) {
      gsap.fromTo(
        strip.current.children,
        { x: 28 * dir, autoAlpha: 0 },
        {
          x: 0,
          autoAlpha: 1,
          duration: 0.45,
          stagger: 0.025 * dir,
          ease: "settle",
          // Hand the look back to the classes: past days stay dimmed.
          clearProps: "opacity,visibility,transform",
        },
      );
    }
    if (shown.current) {
      gsap.fromTo(
        shown.current.children,
        { y: 14, autoAlpha: 0 },
        { y: 0, autoAlpha: 1, duration: 0.5, stagger: 0.06, ease: "settle", clearProps: "all" },
      );
    }
  });

  const swipe = useRef<number | null>(null);

  return (
    <section aria-labelledby="week-title" className="mt-6">
      <div data-reveal className="flex items-center justify-between">
        <h2 id="week-title" className="text-[30px] leading-[1.1] font-light tracking-[-0.03em]">
          {format(selected, "MMMM")}{" "}
          <span className="text-ink-dim">{format(selected, "yyyy")}</span>
        </h2>
        <span className="flex gap-2">
          <button
            type="button"
            aria-label="Previous week"
            disabled={atStart}
            onClick={() => shift(-1)}
            className="flex size-11 items-center justify-center rounded-full border border-pill-line transition-transform duration-300 ease-spring active:scale-90 disabled:opacity-30"
          >
            <ChevronLeft aria-hidden="true" className="size-5" />
          </button>
          <button
            type="button"
            aria-label="Next week"
            onClick={() => shift(1)}
            className="flex size-11 items-center justify-center rounded-full border border-pill-line transition-transform duration-300 ease-spring active:scale-90"
          >
            <ChevronRight aria-hidden="true" className="size-5" />
          </button>
        </span>
      </div>

      <fieldset
        ref={strip}
        data-reveal
        aria-label="Days of the week"
        className="mt-4 grid touch-pan-y grid-cols-7 gap-1"
        onPointerDown={(e) => {
          swipe.current = e.clientX;
        }}
        onPointerUp={(e) => {
          const from = swipe.current;
          swipe.current = null;
          if (from === null) return;
          const dx = e.clientX - from;
          if (Math.abs(dx) > 48) shift(dx < 0 ? 1 : -1);
        }}
      >
        {days.map((d) => {
          const iso = format(d, ISO);
          const n = byDay.get(iso)?.length ?? 0;
          const past = d < today;
          const on = isSameDay(d, selected);
          const isNow = isSameDay(d, today);
          return (
            <button
              key={iso}
              type="button"
              disabled={past}
              aria-pressed={on}
              aria-label={`${format(d, FULL)}${isNow ? ", today" : ""}, ${n ? hearings(n) : "nothing listed"}`}
              onClick={() => pick(d)}
              className={cn(
                "flex min-h-[76px] flex-col items-center justify-start gap-1 rounded-[18px] pt-2.5 transition-colors duration-300",
                on ? "bg-ink text-ground" : "text-ink",
                !on && isNow && "ring-1 ring-ember ring-inset",
                past && "opacity-35",
              )}
            >
              <span
                aria-hidden="true"
                className={cn("text-[12px] font-semibold", on ? "text-ground/70" : "text-ink-dim")}
              >
                {format(d, "EEEEE")}
              </span>
              <span aria-hidden="true" className="font-dots text-[24px] leading-none font-black">
                {format(d, "d")}
              </span>
              <span aria-hidden="true" className="flex h-2 items-center gap-[3px]">
                {Array.from({ length: Math.min(n, 3) }, (_, i) => (
                  // biome-ignore lint/suspicious/noArrayIndexKey: identical dots, one per hearing.
                  <span key={i} className="size-[5px] rounded-full bg-ember" />
                ))}
              </span>
            </button>
          );
        })}
      </fieldset>

      <div ref={shown} aria-live="polite" className="mt-5">
        <h3 key={`h-${full}`} className="text-[15px] leading-[1.4] font-medium text-ink-dim">
          {full}
          {isToday
            ? " · today"
            : differenceInCalendarDays(selected, today) === 1
              ? " · tomorrow"
              : ""}
          {list.length > 0 ? ` · ${hearings(list.length)}` : ""}
        </h3>
        {list.length === 0 ? (
          <div key={`e-${full}`} className="mt-2 flex flex-col gap-3">
            <p className="text-[18px] leading-[1.35] font-medium">Nothing listed.</p>
            {!weekHasAny && nextAfter && (
              <button
                type="button"
                onClick={() => pick(parseISO(nextAfter))}
                className="flex min-h-12 items-center justify-between gap-3 rounded-full border border-pill-line px-5 text-left text-[15px] font-medium transition-transform duration-300 ease-spring active:scale-[0.98]"
              >
                Next hearing: {format(parseISO(nextAfter), FULL)}
                <ArrowRight aria-hidden="true" className="size-5 shrink-0" />
              </button>
            )}
          </div>
        ) : isToday ? (
          <div key={`t-${full}`} className="mt-3 flex flex-col gap-4">
            {list.map((c) => (
              <TodayHearing key={c.id} c={c} />
            ))}
          </div>
        ) : (
          <ul key={`l-${full}`} aria-label={`Hearings on ${full}`} className="mt-1">
            {list.map((c) => (
              <HearingRow key={c.id} c={c} date={full} />
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
