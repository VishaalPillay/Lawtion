import { differenceInCalendarDays, format, isValid, parseISO, startOfDay } from "date-fns";
import { useEffect, useState } from "react";
import type { DiaryCase, ScheduledCase } from "@/features/diary/diary";

/** One court hall on a day, with the lawyer's matters there in the order they are called. */
export interface HallList {
  /** "" when the case has no hall (or court) on record yet. */
  hall: string;
  court: string;
  cases: ScheduledCase[];
}

/** A day with something listed (or today, which is always shown). */
export interface CourtDay {
  iso: string;
  date: Date;
  /** 0 today, 1 tomorrow… */
  inDays: number;
  count: number;
  halls: HallList[];
}

const isScheduled = (c: DiaryCase): c is ScheduledCase => c.nextDate !== null;

/** "Hall 2" before "Hall 10"; a hall not on record yet goes last. */
const byHall = (a: string, b: string) =>
  a === b ? 0 : a === "" ? 1 : b === "" ? -1 : a.localeCompare(b, "en", { numeric: true });

/**
 * The court days in the diary, worked out from the cases themselves: today, then every later
 * date a case is listed on, soonest first. Any number of cases can share a day; they are
 * grouped by hall and put in item order, the way a cause list prints them. Dates already past
 * are left out: the strip looks ahead.
 */
export function courtDays(cases: DiaryCase[], now: Date): CourtDay[] {
  const today = startOfDay(now);
  const todayIso = format(today, "yyyy-MM-dd");
  const byDay = new Map<string, ScheduledCase[]>([[todayIso, []]]);
  for (const c of cases.filter(isScheduled)) {
    const date = parseISO(c.nextDate);
    if (!isValid(date) || date < today) continue;
    const iso = format(date, "yyyy-MM-dd");
    byDay.set(iso, [...(byDay.get(iso) ?? []), c]);
  }
  return [...byDay.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([iso, list]) => {
      const halls = new Map<string, HallList>();
      for (const c of list) {
        const key = `${c.courtHall}|${c.courtName}`;
        const at = halls.get(key) ?? { hall: c.courtHall, court: c.courtName, cases: [] };
        at.cases.push(c);
        halls.set(key, at);
      }
      const date = parseISO(iso);
      return {
        iso,
        date,
        inDays: differenceInCalendarDays(date, today),
        count: list.length,
        halls: [...halls.values()]
          .sort((a, b) => byHall(a.hall, b.hall) || a.court.localeCompare(b.court))
          .map((h) => ({
            ...h,
            cases: h.cases.sort(
              (a, b) =>
                (a.item ?? Number.POSITIVE_INFINITY) - (b.item ?? Number.POSITIVE_INFINITY) ||
                a.title.localeCompare(b.title),
            ),
          })),
      };
    });
}

/**
 * Now, moving on to the next day by itself: the app stays open on a phone for days, and
 * "tomorrow" has to become "today" without a restart. Changes only when the date does.
 */
export function useNow(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const check = () =>
      setNow((was) => (startOfDay(was) < startOfDay(new Date()) ? new Date() : was));
    const timer = window.setInterval(check, 60_000);
    document.addEventListener("visibilitychange", check);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, []);
  return now;
}
