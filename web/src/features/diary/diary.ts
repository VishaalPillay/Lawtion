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
import { api, type Schemas } from "@/lib/api/client";
import { ok, withSession } from "@/lib/api/session";
import { diaryCopy, keepDiaryCopy } from "@/lib/offline/copy";
import { isNetworkFailure } from "@/lib/offline/network";

type TaskOwner = Schemas["TaskOwner"];
type Outcome = Schemas["Outcome"];

/** The fee a saved hearing charged, and whether a payment for it is on record. */
export interface HearingFee {
  amountPaise: number;
  paid: boolean;
  receiptNo: number | null;
}

/** The fee agreed for a case. Money is integer paise, shown as rupees only on screen. */
export interface CaseFee {
  /** Null: not clear yet how it is charged, so nothing is. */
  kind: Schemas["FeeKind"] | null;
  /** Charged each time the lawyer appears, when the kind is per appearance. */
  eachPaise: number | null;
  /** The whole fee, when it is fixed or per stage. */
  totalPaise: number | null;
}

/** One line of a case's money: a fee charged (positive) or a payment (negative). */
export interface MoneyLine {
  id: string;
  kind: Schemas["LedgerKind"];
  amountPaise: number;
  date: string;
  method: Schemas["PaymentMethod"] | null;
  receiptNo: number | null;
  hearingId: string | null;
  note: string | null;
}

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
  /** False on a day the lawyer did not appear: nothing was charged. */
  appeared: boolean;
  /** The appearance fee this hearing charged, if any. */
  fee: HearingFee | null;
}

/** Someone else connected to a case. */
export interface CaseContact {
  id: string;
  /** "" when only their phone is known so far. */
  name: string;
  role: Schemas["ContactRole"];
  relation: string;
  /** E.164, or "" when not on record. */
  phone: string;
}

export interface DiaryCase {
  id: string;
  /** "" until it has one: a matter can be taken on before it is filed. */
  caseNumber: string;
  title: string;
  /** Both parties in full, where the title may shorten them; "" on an older kept copy. */
  petitioner: string;
  respondent: string;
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
  ourSide: Schemas["OurSide"] | null;
  caseType: Schemas["CaseType"] | null;
  /** The other side's own phone: E.164, or "" when not on record. */
  oppositePartyPhone: string;
  oppositeAdvocate: string;
  /** E.164, or "" when not on record. */
  oppositeAdvocatePhone: string;
  /** What the client alleges, in the lawyer's words. */
  allegations: string[];
  /** The advance agreed, and whether it is on record as paid. Null: none agreed. */
  advancePaise: number | null;
  advancePaid: boolean | null;
  /** Other people connected to the case: family, surety, witness. */
  contacts: CaseContact[];
  fee: CaseFee | null;
  /** Fees charged so far, payments so far, and what the client owes (negative: in credit). */
  billedPaise: number;
  paidPaise: number;
  balancePaise: number;
  /** The case's money, newest first. */
  money: MoneyLine[];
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
  /**
   * Set only when the phone is offline and this is the copy kept from the last time the diary
   * loaded: when that was (ISO). The screens say so, so nobody mistakes it for live.
   */
  savedAt?: string;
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
  const diary: { demo: boolean; cases: BareCase[]; tasks: DiaryTask[] } = {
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
  // The demo has no money on record: no fee agreed, nothing billed or paid.
  return {
    ...diary,
    cases: diary.cases.map((c) => ({
      ...c,
      history: c.history.map((h) => ({ ...h, appeared: true, fee: null })),
      ...NO_MONEY,
    })),
  };
}

/** The demo's cases as written above: their money and fees are added by `demoDiary`. */
type BareCase = Omit<DiaryCase, keyof typeof NO_MONEY | "history"> & {
  history: Omit<HearingEntry, "appeared" | "fee">[];
};

/** A case's details before any fee or money is on record. */
export const NO_MONEY = {
  petitioner: "",
  respondent: "",
  ourSide: null,
  caseType: null,
  oppositePartyPhone: "",
  oppositeAdvocate: "",
  oppositeAdvocatePhone: "",
  allegations: [],
  advancePaise: null,
  advancePaid: null,
  contacts: [],
  fee: null,
  billedPaise: 0,
  paidPaise: 0,
  balancePaise: 0,
  money: [],
} satisfies Partial<DiaryCase>;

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

export const diaryKey = () => ["diary", format(new Date(), "yyyy-MM-dd")];

/** One case from the API, in the shape the diary screens read. */
export function caseFromApi(c: Schemas["CaseDetail"]): DiaryCase {
  return {
    id: c.id,
    caseNumber: c.case_number ?? "",
    title: c.title,
    petitioner: c.petitioner,
    respondent: c.respondent,
    category: c.category ?? "",
    courtName: c.court_name ?? "",
    courtHall: c.court_hall ?? "",
    clientName: c.client_name ?? "",
    clientPhone: c.client_phone ?? "",
    clientLanguage: c.client_language ?? "en",
    nextDate: c.next_date ?? null,
    // Unknown until the lawyer records it: screens show "--", never a guess.
    item: c.next_item_no ?? null,
    purpose: c.next_purpose ?? "",
    history: (c.history ?? []).map((h) => ({
      id: h.id,
      date: h.hearing_date,
      outcome: h.outcome,
      purpose: h.next_purpose ?? null,
      note: null,
      directions: h.directions ?? [],
      shared: h.client_update_shared ?? false,
      appeared: h.appeared ?? true,
      fee: h.fee
        ? { amountPaise: h.fee.amount_paise, paid: h.fee.paid, receiptNo: h.fee.receipt_no ?? null }
        : null,
    })),
    ourSide: c.our_side ?? null,
    caseType: c.case_type ?? null,
    oppositeAdvocate: c.opposite_advocate ?? "",
    oppositeAdvocatePhone: c.opposite_advocate_phone ?? "",
    oppositePartyPhone: c.opposite_party_phone ?? "",
    allegations: c.allegations ?? [],
    advancePaise: c.advance_paise ?? null,
    advancePaid: c.advance_paid ?? null,
    contacts: (c.contacts ?? []).map((p) => ({
      id: p.id,
      name: p.name ?? "",
      role: p.role ?? "other",
      relation: p.relation ?? "",
      phone: p.phone ?? "",
    })),
    fee: c.fee ? feeFromApi(c.fee) : null,
    billedPaise: c.billed_paise ?? 0,
    paidPaise: c.paid_paise ?? 0,
    balancePaise: c.balance_paise ?? 0,
    money: (c.ledger ?? []).map((l) => ({
      id: l.id,
      kind: l.kind,
      amountPaise: l.amount_paise,
      date: l.occurred_on,
      method: l.method ?? null,
      receiptNo: l.receipt_no ?? null,
      hearingId: l.hearing_entry_id ?? null,
      note: l.note ?? null,
    })),
  };
}

export function feeFromApi(f: Schemas["FeeAgreementOut"]): CaseFee {
  return {
    kind: f.kind ?? null,
    eachPaise: f.appearance_fee_paise ?? null,
    totalPaise: f.total_paise ?? null,
  };
}

/** What a hearing will charge if the lawyer appears: the per-appearance fee, else nothing. */
export function appearanceFee(c: DiaryCase | undefined): number | null {
  return c?.fee?.kind === "per_appearance" ? c.fee.eachPaise : null;
}

export function taskFromApi(t: Schemas["TaskOut"]): DiaryTask {
  return {
    id: t.id,
    caseId: t.case_id,
    owner: t.owner,
    description: t.description,
    done: t.status === "done",
  };
}

/** Load the whole diary: the workspace, every case with its history, and every task. */
export async function fetchDiary(): Promise<Diary> {
  // One round trip for everything (GET /api/diary), not one per case.
  const diary = ok(await withSession(() => api.GET("/api/diary")), "open your diary");
  return {
    demo: diary.workspace.kind === "demo",
    cases: diary.cases.map(caseFromApi),
    tasks: diary.tasks.map(taskFromApi),
  };
}

/**
 * The diary from the API, kept on the phone after every load so it can still be read with no
 * signal (court corridors). Offline, the kept copy comes back marked with when it was saved.
 */
export async function fetchDiaryKeepingCopy(): Promise<Diary> {
  try {
    const diary = await fetchDiary();
    keepDiaryCopy(diary);
    return diary;
  } catch (e) {
    const kept = diaryCopy<Diary>();
    if (kept && isNetworkFailure(e)) {
      // A copy kept by an older version of the app may lack details added since.
      const cases = kept.diary.cases.map((c) => ({ ...NO_MONEY, ...c }));
      return { ...kept.diary, cases, savedAt: kept.savedAt };
    }
    throw e;
  }
}

/** The lawyer's diary from the API. The screens read only this hook. */
export function useDiary() {
  return useQuery({
    queryKey: diaryKey(),
    queryFn: fetchDiaryKeepingCopy,
    staleTime: 30_000,
  });
}

export interface NewCase {
  /** "" when it has none yet. */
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
  ourSide?: Schemas["OurSide"] | null;
  caseType?: Schemas["CaseType"] | null;
  oppositePartyPhone?: string;
  oppositeAdvocate?: string;
  oppositeAdvocatePhone?: string;
  /** What the client alleges, in the lawyer's words. */
  allegations?: string[];
  /** The fee agreed, if one was said or typed. */
  fee?: Schemas["FeeAgreementIn"] | null;
  /** An advance named; a payment only when `advancePaid`. */
  advancePaise?: number | null;
  advancePaid?: boolean;
  contacts?: Schemas["ContactIn"][];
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
    ...NO_MONEY,
    petitioner: input.petitioner.trim(),
    respondent: input.respondent.trim(),
  };
}

const orNull = (s: string) => s.trim() || null;

/** Quick-add a case: POST /api/cases, then show it in every screen straight away. */
export function useAddCase() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (input: NewCase): Promise<DiaryCase> => {
      const created = ok(
        await withSession(() =>
          api.POST("/api/cases", {
            body: {
              case_number: orNull(input.caseNumber),
              petitioner: input.petitioner.trim(),
              respondent: input.respondent.trim(),
              category: orNull(input.category),
              court_name: orNull(input.courtName),
              court_hall: orNull(input.courtHall),
              client_name: orNull(input.clientName),
              client_phone: orNull(input.clientPhone.replace(/[^\d+]/g, "")),
              client_language: input.clientLanguage,
              next_date: input.nextDate,
              our_side: input.ourSide ?? null,
              case_type: input.caseType ?? null,
              opposite_party_phone: orNull(input.oppositePartyPhone ?? ""),
              opposite_advocate: orNull(input.oppositeAdvocate ?? ""),
              opposite_advocate_phone: orNull(input.oppositeAdvocatePhone ?? ""),
              allegations: input.allegations ?? [],
              fee: input.fee ?? null,
              advance_paise: input.advancePaise ?? null,
              // Naming an advance is not paying it: only the lawyer's "paid" records a payment.
              advance_paid: (input.advancePaid ?? false) && input.advancePaise != null,
              contacts: input.contacts ?? [],
            },
          }),
        ),
        "file the case",
      );
      return caseFromApi({ ...created, history: [], open_tasks: [] });
    },
    onSuccess: (added) => {
      client.setQueryData<Diary>(diaryKey(), (d) => (d ? { ...d, cases: [...d.cases, added] } : d));
      void client.invalidateQueries({ queryKey: ["diary"] });
    },
  });
}

/** Add or correct details of a saved case: only the fields in `patch` change. */
export function useUpdateCase() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (v: { caseId: string; patch: Schemas["CasePatch"] }) =>
      ok(
        await withSession(() =>
          api.PATCH("/api/cases/{case_id}", {
            params: { path: { case_id: v.caseId } },
            body: v.patch,
          }),
        ),
        "save the change",
      ),
    onSuccess: (saved) => {
      // On every screen straight away; the reload then brings anything else it touched.
      const changed = caseFromApi(saved);
      client.setQueryData<Diary>(
        diaryKey(),
        (d) => d && { ...d, cases: d.cases.map((c) => (c.id === changed.id ? changed : c)) },
      );
      return client.invalidateQueries({ queryKey: ["diary"] });
    },
  });
}

const fold = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");

/**
 * Find cases the way lawyers say them: "412/2025", "os 412", "ramesh", "hall 4". Every word
 * of the query must appear somewhere in the case number, parties, client, court, category or
 * allegations, ignoring dots, slashes and spaces. Server search (pg_trgm) replaces this with the Cases API.
 */
export function searchCases(cases: DiaryCase[], query: string): DiaryCase[] {
  const words = query
    .split(/[^\p{L}\p{N}]+/u)
    .map(fold)
    .filter(Boolean);
  if (words.length === 0) return cases;
  return cases.filter((c) => {
    const haystack = fold(
      [
        c.caseNumber,
        c.title,
        c.clientName,
        c.courtName,
        c.courtHall,
        c.category,
        ...c.allegations,
      ].join(" "),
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
 * Tick a task off (or back on, to undo). The tick shows at once on every screen, then
 * PATCH /api/tasks/{id} saves it; if the save fails the tick is undone and the diary reloads.
 */
export function useToggleTask() {
  const client = useQueryClient();
  return (taskId: string) => {
    const key = diaryKey();
    const before = client.getQueryData<Diary>(key);
    const task = before?.tasks.find((t) => t.id === taskId);
    if (!before || !task) return;
    const done = !task.done;
    client.setQueryData<Diary>(key, {
      ...before,
      tasks: before.tasks.map((t) => (t.id === taskId ? { ...t, done } : t)),
    });
    void withSession(() =>
      api.PATCH("/api/tasks/{task_id}", {
        params: { path: { task_id: taskId } },
        body: { status: done ? "done" : "open" },
      }),
    )
      .then((r) => ok(r, "save the task"))
      .catch(() => {
        client.setQueryData<Diary>(key, before);
        void client.invalidateQueries({ queryKey: ["diary"] });
      });
  };
}
