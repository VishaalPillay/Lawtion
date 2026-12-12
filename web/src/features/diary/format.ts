import { differenceInCalendarDays, format, parseISO, startOfDay } from "date-fns";

const CASE_NO = /^(.*?)\s*No\.?\s*(\d+)\s+of\s+(\d{4})$/i;

/**
 * Case numbers the way they are written on file tabs and spines.
 * "O.S. No. 412 of 2025" → "O.S. 412/2025", or "O.S.412/25" when `compact` (a spine).
 * Anything that does not look like "<type> No. <n> of <year>" is returned unchanged.
 */
export function shortCaseNo(caseNumber: string, compact = false): string {
  const m = CASE_NO.exec(caseNumber.trim());
  if (!m) return caseNumber;
  const [, type = "", num = "", year = ""] = m;
  if (!compact) return `${type.trim()} ${num}/${year}`;
  // Long types lose their dots on a spine: "H.M.O.P." → "HMOP.", "O.S." stays.
  const letters = type.replace(/[\s.]+/g, "");
  const prefix = letters.length > 2 ? `${letters}.` : type.replace(/\s+/g, "");
  return `${prefix}${num}/${year.slice(2)}`;
}

/** "Ramesh vs Suresh, O.S. No. 412 of 2025", or the title alone before it has a number. */
export function caseName(c: { title: string; caseNumber: string }): string {
  return [c.title, c.caseNumber].filter(Boolean).join(", ");
}

/** "TODAY", "TOMORROW", or the short weekday ("TUE") for a hearing date stamp. */
export function stampDay(iso: string, now: Date): string {
  const d = differenceInCalendarDays(parseISO(iso), startOfDay(now));
  if (d === 0) return "TODAY";
  if (d === 1) return "TOMORROW";
  return format(parseISO(iso), "EEE").toUpperCase();
}

/** "29·11·2026", the way a printed cause list dates itself. */
export function causeListDate(iso: string): string {
  return format(parseISO(iso), "dd·MM·yyyy");
}

const STAMPS: Record<string, string> = {
  adjourned: "Adjourned",
  heard: "Heard",
  order_reserved: "Reserved",
  disposed: "Disposed",
};

/** The word stamped on a file for its last recorded outcome; "Filed" before any hearing. */
export function outcomeStamp(outcome: string | undefined): string {
  return outcome ? (STAMPS[outcome] ?? outcome) : "Filed";
}

/** "Today · Sunday, 29 November 2026", "Monday, 7 December 2026" or "No date listed". */
export function hearingDateLine(iso: string | null, now: Date): string {
  if (!iso) return "No date listed";
  const date = parseISO(iso);
  const full = format(date, "EEEE, d MMMM yyyy");
  const d = differenceInCalendarDays(date, startOfDay(now));
  if (d === 0) return `Today · ${full}`;
  if (d === 1) return `Tomorrow · ${full}`;
  if (d < 0) return `Last listed ${full}`;
  return full;
}
