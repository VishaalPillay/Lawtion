import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addBusinessDays,
  addDays,
  differenceInCalendarDays,
  format,
  isSameDay,
  isWeekend,
  parseISO,
  startOfDay,
  subDays,
} from "date-fns";
import type { Schemas } from "@/lib/api/client";

type TaskOwner = Schemas["TaskOwner"];
type Outcome = Schemas["Outcome"];

/** One past hearing in a case's diary. */
export interface HearingEntry {
  id: string;
  /** ISO date the hearing happened. */
  date: string;
  outcome: Outcome;
  /** What the next hearing was set for. */
  purpose: string | null;
  /** A one-line summary in the lawyer's words. */
  note: string | null;
  directions: string[];
  /** Whether the client update was shared. */
  shared: boolean;
}

export interface DiaryCase {
  id: string;
  caseNumber: string;
  title: string;
  category: string;
  courtName: string;
  courtHall: string;
  clientName: string;
  /** E.164, from the seed. Fictional. */
  clientPhone: string;
  clientLanguage: "ta" | "hi" | "en";
  /** ISO date of the next hearing, or null when none is listed. */
  nextDate: string | null;
  /** Item number on that day's cause list, when known. */
  item: number | null;
  purpose: string;
  /** Past hearings, newest first. */
  history: HearingEntry[];
}

/** A case with a hearing on the calendar. */
export type ScheduledCase = DiaryCase & { nextDate: string };

export interface DiaryTask {
  id: string;
  caseId: string;
  owner: TaskOwner;
  description: string;
  done: boolean;
}

export interface Diary {
  cases: DiaryCase[];
  tasks: DiaryTask[];
  /** True while this is the built-in fictional demo diary, not the lawyer's own. */
  demo: boolean;
}

/** UUID-shaped, like real case ids, so they pass the API's `case_id` validation. */
export const DEMO_IDS = {
  ramesh412: "00000000-0000-4000-8000-000000000412",
  lakshmi156: "00000000-0000-4000-8000-000000000156",
  anita2031: "00000000-0000-4000-8000-000000002031",
  ramesh88: "00000000-0000-4000-8000-000000000088",
  joseph977: "00000000-0000-4000-8000-000000000977",
} as const;

/**
 * The fictional demo diary from fixtures/seed/demo.yaml, with a short invented hearing
 * history per case. Dates are set relative to the device's today so the demo never goes
 * stale: on a weekday, one hearing today (to record after court) and the rest over the next
 * court days. Courts don't sit on weekends, so no demo hearing ever lands on one: on a
 * Saturday or Sunday the first hearing is on Monday. Every name, number and event here is made up.
 */
export function demoDiary(today: Date): Diary {
  const on = (days: number) => format(courtDay(today, days), "yyyy-MM-dd");
  return {
    demo: true,
    cases: [
      {
        id: DEMO_IDS.ramesh412,
        caseNumber: "O.S. No. 412 of 2025",
        title: "Ramesh vs Suresh",
        category: "Rental dispute",
        courtName: "II Additional District Court, Chennai",
        courtHall: "Hall 4",
        clientName: "Ramesh Kumar",
        clientPhone: "+919800000001",
        clientLanguage: "ta",
        nextDate: on(0),
        item: 12,
        purpose: "Evidence",
        history: [
          {
            id: "h-412-2",
            date: on(-21),
            outcome: "adjourned",
            purpose: "Evidence",
            note: "Counter filed by the respondent.",
            directions: ["Petitioner to file proof affidavit"],
            shared: true,
          },
          {
            id: "h-412-1",
            date: on(-49),
            outcome: "adjourned",
            purpose: "Counter",
            note: null,
            directions: ["Respondent to file counter"],
            shared: true,
          },
        ],
      },
      {
        id: DEMO_IDS.lakshmi156,
        caseNumber: "H.M.O.P. No. 156 of 2025",
        title: "Lakshmi vs Karthik",
        category: "Family",
        courtName: "Family Court, Chennai",
        courtHall: "Hall 1",
        clientName: "Lakshmi Narayanan",
        clientPhone: "+919800000002",
        clientLanguage: "ta",
        nextDate: on(1),
        item: 7,
        purpose: "Counter",
        history: [
          {
            id: "h-156-1",
            date: on(-28),
            outcome: "adjourned",
            purpose: "Counter",
            note: "Respondent sought time.",
            directions: ["Respondent to file counter affidavit"],
            shared: true,
          },
        ],
      },
      {
        id: DEMO_IDS.anita2031,
        caseNumber: "C.C. No. 2031 of 2025",
        title: "Anita Sharma vs Bright Builders",
        category: "Cheque bounce (NI Act s.138)",
        courtName: "Metropolitan Magistrate Court, Saidapet",
        courtHall: "Court 7",
        clientName: "Anita Sharma",
        clientPhone: "+919800000003",
        clientLanguage: "hi",
        nextDate: on(1),
        item: 23,
        purpose: "Cross-examination",
        history: [
          {
            id: "h-2031-1",
            date: on(-14),
            outcome: "heard",
            purpose: "Cross-examination",
            note: "Chief examination of the complainant completed.",
            directions: [],
            shared: false,
          },
        ],
      },
      {
        id: DEMO_IDS.ramesh88,
        caseNumber: "O.S. No. 88 of 2024",
        title: "Ramesh vs Saravanan",
        category: "Money recovery",
        courtName: "II Additional District Court, Chennai",
        courtHall: "Hall 2",
        clientName: "Ramesh Kumar",
        clientPhone: "+919800000001",
        clientLanguage: "ta",
        nextDate: on(2),
        item: 4,
        purpose: "Arguments",
        history: [
          {
            id: "h-88-1",
            date: on(-30),
            outcome: "adjourned",
            purpose: "Arguments",
            note: null,
            directions: [],
            shared: true,
          },
        ],
      },
      {
        id: DEMO_IDS.joseph977,
        caseNumber: "O.S. No. 977 of 2023",
        title: "Joseph vs Chennai Metro Housing",
        category: "Property",
        courtName: "City Civil Court, Chennai",
        courtHall: "Hall 4",
        clientName: "Joseph Fernandes",
        clientPhone: "+919800000004",
        clientLanguage: "en",
        nextDate: on(3),
        item: 31,
        purpose: "Orders",
        history: [
          {
            id: "h-977-1",
            date: on(-20),
            outcome: "heard",
            purpose: "Orders",
            note: "Arguments of both sides heard.",
            directions: [],
            shared: true,
          },
        ],
      },
    ],
    tasks: [
      {
        id: "demo-task-1",
        caseId: DEMO_IDS.ramesh412,
        owner: "client",
        description: "Bring the rent receipts",
        done: false,
      },
      {
        id: "demo-task-2",
        caseId: DEMO_IDS.anita2031,
        owner: "lawyer",
        description: "Prepare the cross-examination",
        done: false,
      },
      {
        id: "demo-task-3",
        caseId: DEMO_IDS.lakshmi156,
        owner: "opposite_party",
        description: "File the counter affidavit",
        done: false,
      },
      {
        id: "demo-task-4",
        caseId: DEMO_IDS.ramesh412,
        owner: "lawyer",
        description: "Prepare the proof affidavit",
        done: false,
      },
      {
        id: "demo-task-5",
        caseId: DEMO_IDS.joseph977,
        owner: "client",
        description: "Bring the society's allotment letter",
        done: true,
      },
    ],
  };
}

/**
 * A weekday `days` court days from `today`. 0 is today when court sits, else the next Monday;
 * later days skip weekends. Past days (negative) step back to the Friday before a weekend.
 */
export function courtDay(today: Date, days: number): Date {
  const day0 = startOfDay(today);
  if (days < 0) {
    let d = addDays(day0, days);
    while (isWeekend(d)) d = subDays(d, 1);
    return d;
  }
  let first = day0;
  while (isWeekend(first)) first = addDays(first, 1);
  return addBusinessDays(first, days);
}

const diaryKey = () => ["diary", format(new Date(), "yyyy-MM-dd")];

/**
 * The lawyer's diary. TODO(workstream C contract): replace the demo with GET /api/cases and
 * GET /api/tasks once they are in the OpenAPI schema; the screens read only this hook.
 */
export function useDiary() {
  return useQuery({
    queryKey: diaryKey(),
    queryFn: async () => demoDiary(new Date()),
    staleTime: Number.POSITIVE_INFINITY,
  });
}

export interface NewCase {
  caseNumber: string;
  petitioner: string;
  respondent: string;
  category: string;
  courtName: string;
  courtHall: string;
  clientName: string;
  clientPhone: string;
  clientLanguage: "ta" | "hi" | "en";
  nextDate: string | null;
}

export function newCaseFrom(input: NewCase, id: string): DiaryCase {
  return {
    id,
    caseNumber: input.caseNumber.trim(),
    title: `${input.petitioner.trim()} vs ${input.respondent.trim()}`,
    category: input.category.trim(),
    courtName: input.courtName.trim(),
    courtHall: input.courtHall.trim(),
    clientName: input.clientName.trim(),
    clientPhone: input.clientPhone.replace(/[^\d+]/g, ""),
    clientLanguage: input.clientLanguage,
    nextDate: input.nextDate,
    item: null,
    purpose: "",
    history: [],
  };
}

/**
 * Quick-add a case. TODO(workstream C contract): POST /api/cases. Until then the case lives in
 * this device's diary cache for the session, and the screen says so.
 */
export function useAddCase() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (input: NewCase) => newCaseFrom(input, crypto.randomUUID()),
    onSuccess: (added) => {
      client.setQueryData<Diary>(diaryKey(), (d) => (d ? { ...d, cases: [...d.cases, added] } : d));
    },
  });
}

const fold = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");

/**
 * Find cases the way lawyers say them: "412/2025", "os 412", "ramesh", "hall 4". Every word
 * of the query must appear somewhere in the case number, parties, client, court or category,
 * ignoring dots, slashes and spaces. Server search (pg_trgm) replaces this with the Cases API.
 */
export function searchCases(cases: DiaryCase[], query: string): DiaryCase[] {
  const words = query
    .split(/[^\p{L}\p{N}]+/u)
    .map(fold)
    .filter(Boolean);
  if (words.length === 0) return cases;
  return cases.filter((c) => {
    const haystack = fold(
      [c.caseNumber, c.title, c.clientName, c.courtName, c.courtHall, c.category].join(" "),
    );
    return words.every((w) => haystack.includes(w));
  });
}

/** Soonest hearing first; cases with no date listed go last. */
export function byNextDate(a: DiaryCase, b: DiaryCase) {
  if (a.nextDate === b.nextDate) return a.title.localeCompare(b.title);
  if (!a.nextDate) return 1;
  if (!b.nextDate) return -1;
  return a.nextDate.localeCompare(b.nextDate);
}

export interface CourtGroup {
  key: string;
  courtName: string;
  courtHall: string;
  cases: ScheduledCase[];
}

export interface Agenda {
  today: CourtGroup[];
  next: { date: Date; groups: CourtGroup[] } | null;
  later: ScheduledCase[];
}

const byHall = (a: DiaryCase, b: DiaryCase) =>
  a.courtName.localeCompare(b.courtName) ||
  a.courtHall.localeCompare(b.courtHall, undefined, { numeric: true });

const isScheduled = (c: DiaryCase): c is ScheduledCase => c.nextDate !== null;

/** Hearings grouped by court and hall, the way a lawyer walks the court complex. */
export function groupByCourt(cases: ScheduledCase[]): CourtGroup[] {
  const groups = new Map<string, CourtGroup>();
  for (const c of [...cases].sort(byHall)) {
    const key = `${c.courtName}|${c.courtHall}`;
    const group = groups.get(key) ?? {
      key,
      courtName: c.courtName,
      courtHall: c.courtHall,
      cases: [],
    };
    group.cases.push(c);
    groups.set(key, group);
  }
  return [...groups.values()];
}

/** Days from `today` to the case's next hearing; null when none is listed. */
export function daysUntil(c: DiaryCase, today: Date): number | null {
  return c.nextDate ? differenceInCalendarDays(parseISO(c.nextDate), startOfDay(today)) : null;
}

/** Today's hearings, the next day that has any, and the rest of the coming week. */
export function buildAgenda(cases: DiaryCase[], today: Date, horizonDays = 7): Agenda {
  const day0 = startOfDay(today);
  const inDays = (c: ScheduledCase) => differenceInCalendarDays(parseISO(c.nextDate), day0);
  const upcoming = cases
    .filter(isScheduled)
    .filter((c) => inDays(c) >= 0 && inDays(c) <= horizonDays)
    .sort((a, b) => a.nextDate.localeCompare(b.nextDate) || byHall(a, b));
  const future = upcoming.filter((c) => inDays(c) > 0);
  const first = future[0];
  const nextDate = first ? parseISO(first.nextDate) : null;
  const nextCases = nextDate ? future.filter((c) => isSameDay(parseISO(c.nextDate), nextDate)) : [];
  return {
    today: groupByCourt(upcoming.filter((c) => inDays(c) === 0)),
    next: nextDate ? { date: nextDate, groups: groupByCourt(nextCases) } : null,
    later: future.filter((c) => !nextCases.includes(c)),
  };
}

/** "Today", "Tomorrow", or the weekday for days further out. */
export function dayLabel(date: Date, today: Date) {
  const d = differenceInCalendarDays(date, startOfDay(today));
  if (d === 0) return "Today";
  if (d === 1) return "Tomorrow";
  return format(date, "EEEE");
}

export function greeting(now: Date) {
  const h = now.getHours();
  if (h < 12) return "Good morning.";
  if (h < 17) return "Good afternoon.";
  return "Good evening.";
}

/**
 * Tick a task off (or back on). TODO(workstream C contract): PATCH /api/tasks/{id}. Until
 * then the tick lives in this device's diary cache, shared by every screen.
 */
export function useToggleTask() {
  const client = useQueryClient();
  return (taskId: string) =>
    client.setQueryData<Diary>(diaryKey(), (d) =>
      d ? { ...d, tasks: d.tasks.map((t) => (t.id === taskId ? { ...t, done: !t.done } : t)) } : d,
    );
}
