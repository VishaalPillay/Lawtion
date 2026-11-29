import { format, parseISO } from "date-fns";
import type { HearingDraft, Schemas } from "@/lib/api/client";

/**
 * The confirm card's working copy of a HearingDraft. It stays client-side until the lawyer
 * confirms: nothing here talks to the server. Every edit is recorded for the audit trail
 * that POST /api/hearings keeps (ARCHITECTURE §3 "stateless until confirmation").
 */

export type FieldStatus = Schemas["FieldStatus"];
export type Outcome = Schemas["Outcome"];
export type TaskOwner = Schemas["TaskOwner"];
export type CaseCandidate = Schemas["CaseCandidate"];

export interface Field<T> {
  value: T | null;
  status: FieldStatus;
  /** Transcript span the value came from. Null once the lawyer has set the value. */
  evidence: string | null;
  note: string | null;
}

export interface Direction extends Field<string> {
  id: string;
}

export interface Task {
  id: string;
  owner: Field<TaskOwner>;
  description: string;
  evidence: string | null;
}

export interface Correction {
  field: string;
  from: unknown;
  to: unknown;
  at: string;
}

export interface ReviewDraft {
  transcript: string;
  inputLanguage: Schemas["Language"];
  hearingDate: string;
  caseMatch: {
    status: Schemas["CaseMatchStatus"];
    caseId: string | null;
    candidates: CaseCandidate[];
  };
  outcome: Field<Outcome>;
  nextDate: Field<string>;
  purpose: Field<string>;
  directions: Direction[];
  tasks: Task[];
  flags: string[];
  source: Schemas["ExtractionSource"];
  corrections: Correction[];
}

export const OUTCOMES: { value: Outcome; label: string }[] = [
  { value: "adjourned", label: "Adjourned" },
  { value: "heard", label: "Heard" },
  { value: "order_reserved", label: "Order reserved" },
  { value: "disposed", label: "Disposed" },
];

export const OWNERS: { value: TaskOwner; label: string }[] = [
  { value: "lawyer", label: "Me" },
  { value: "client", label: "Client" },
  { value: "opposite_party", label: "Opposite party" },
];

/** Common purposes, offered as one-tap chips when the lawyer fixes the purpose. */
export const PURPOSES = [
  "Evidence",
  "Arguments",
  "Counter",
  "Cross-examination",
  "Orders",
  "Judgment",
  "Hearing",
];

let seq = 0;
const nextId = (prefix: string) => `${prefix}-${++seq}`;

type RawField<T> = {
  value?: T | null;
  status: FieldStatus;
  evidence?: string | null;
  note?: string | null;
};

function field<T>(raw?: RawField<T>): Field<T> {
  return {
    value: raw?.value ?? null,
    status: raw?.status ?? "missing",
    evidence: raw?.evidence ?? null,
    note: raw?.note ?? null,
  };
}

/** Values the lawyer sets are theirs: confirmed, with no transcript evidence to show. */
function setByLawyer<T>(value: T | null): Field<T> {
  return { value, status: value === null ? "missing" : "ok", evidence: null, note: null };
}

export function toReview(draft: HearingDraft): ReviewDraft {
  return {
    transcript: draft.transcript,
    inputLanguage: draft.input_language ?? "en",
    hearingDate: draft.hearing_date,
    caseMatch: {
      status: draft.case_match?.status ?? "none",
      caseId: draft.case_match?.case_id ?? null,
      candidates: draft.case_match?.candidates ?? [],
    },
    outcome: field(draft.outcome),
    nextDate: field(draft.next_date),
    purpose: field(draft.next_purpose),
    directions: (draft.directions ?? []).map((d) => ({ ...field(d), id: nextId("direction") })),
    tasks: (draft.tasks ?? []).map((t) => ({
      id: nextId("task"),
      owner: field(t.owner),
      description: t.description,
      evidence: t.evidence ?? null,
    })),
    flags: draft.flags ?? [],
    source: draft.extraction_source ?? "rules",
    corrections: [],
  };
}

export type DraftAction =
  | { type: "case"; caseId: string }
  | { type: "outcome"; value: Outcome }
  | { type: "nextDate"; value: string | null }
  | { type: "hearingDate"; value: string }
  | { type: "purpose"; value: string }
  | { type: "direction"; id: string; value: string }
  | { type: "addDirection"; value: string }
  | { type: "removeDirection"; id: string }
  | { type: "task"; id: string; description: string; owner: TaskOwner }
  | { type: "addTask"; description: string; owner: TaskOwner }
  | { type: "removeTask"; id: string }
  /** A spoken correction the server understood: take only the fields it says it changed. */
  | { type: "voice"; result: HearingDraft; changed: string[] }
  /** Undo a voice correction: put back the card exactly as it was before it. */
  | { type: "restore"; draft: ReviewDraft };

function audit(d: ReviewDraft, fieldName: string, from: unknown, to: unknown): ReviewDraft {
  return {
    ...d,
    corrections: [...d.corrections, { field: fieldName, from, to, at: new Date().toISOString() }],
  };
}

export function reviewReducer(d: ReviewDraft, a: DraftAction): ReviewDraft {
  switch (a.type) {
    case "case":
      return audit(
        { ...d, caseMatch: { ...d.caseMatch, status: "matched", caseId: a.caseId } },
        "case_id",
        d.caseMatch.caseId,
        a.caseId,
      );
    case "outcome":
      return audit({ ...d, outcome: setByLawyer(a.value) }, "outcome", d.outcome.value, a.value);
    case "nextDate":
      return audit(
        { ...d, nextDate: setByLawyer(a.value) },
        "next_date",
        d.nextDate.value,
        a.value,
      );
    case "hearingDate":
      return audit({ ...d, hearingDate: a.value }, "hearing_date", d.hearingDate, a.value);
    case "purpose": {
      const value = a.value.trim() || null;
      return audit({ ...d, purpose: setByLawyer(value) }, "next_purpose", d.purpose.value, value);
    }
    case "direction": {
      const before = d.directions.find((x) => x.id === a.id);
      const directions = d.directions.map((x) =>
        x.id === a.id ? { ...setByLawyer(a.value.trim()), id: x.id } : x,
      );
      return audit({ ...d, directions }, "directions", before?.value ?? null, a.value.trim());
    }
    case "addDirection": {
      const added = { ...setByLawyer(a.value.trim()), id: nextId("direction") };
      return audit({ ...d, directions: [...d.directions, added] }, "directions", null, added.value);
    }
    case "removeDirection": {
      const before = d.directions.find((x) => x.id === a.id);
      const directions = d.directions.filter((x) => x.id !== a.id);
      return audit({ ...d, directions }, "directions", before?.value ?? null, null);
    }
    case "task": {
      const before = d.tasks.find((t) => t.id === a.id);
      const tasks = d.tasks.map((t) =>
        t.id === a.id
          ? { ...t, description: a.description.trim(), owner: setByLawyer(a.owner), evidence: null }
          : t,
      );
      return audit(
        { ...d, tasks },
        "tasks",
        before ? { owner: before.owner.value, description: before.description } : null,
        { owner: a.owner, description: a.description.trim() },
      );
    }
    case "addTask": {
      const task: Task = {
        id: nextId("task"),
        owner: setByLawyer(a.owner),
        description: a.description.trim(),
        evidence: null,
      };
      return audit({ ...d, tasks: [...d.tasks, task] }, "tasks", null, {
        owner: a.owner,
        description: task.description,
      });
    }
    case "removeTask": {
      const before = d.tasks.find((t) => t.id === a.id);
      return audit(
        { ...d, tasks: d.tasks.filter((t) => t.id !== a.id) },
        "tasks",
        before ? { owner: before.owner.value, description: before.description } : null,
        null,
      );
    }
    case "voice": {
      // Fields keep the server's status and evidence: a year it had to assume stays amber.
      const heard = toReview(a.result);
      let next = d;
      for (const name of a.changed) {
        if (name === "next_date")
          next = audit(
            { ...next, nextDate: heard.nextDate },
            name,
            next.nextDate.value,
            heard.nextDate.value,
          );
        else if (name === "next_purpose")
          next = audit(
            { ...next, purpose: heard.purpose },
            name,
            next.purpose.value,
            heard.purpose.value,
          );
        else if (name === "outcome")
          next = audit(
            { ...next, outcome: heard.outcome },
            name,
            next.outcome.value,
            heard.outcome.value,
          );
        else if (name === "tasks")
          next = audit(
            { ...next, tasks: heard.tasks },
            name,
            taskList(next.tasks),
            taskList(heard.tasks),
          );
      }
      return next;
    }
    case "restore":
      return a.draft;
  }
}

const taskList = (tasks: Task[]) =>
  tasks.map((t) => ({ owner: t.owner.value, description: t.description }));

function extracted<T>(f: Field<T>) {
  return { value: f.value, status: f.status, evidence: f.evidence, note: f.note };
}

/**
 * The card as it stands, lawyer's edits included, back in the server's HearingDraft shape:
 * what POST /api/drafts/correct corrects. Nothing is saved by sending it.
 */
export function toHearingDraft(d: ReviewDraft): HearingDraft {
  return {
    transcript: d.transcript,
    input_language: d.inputLanguage,
    hearing_date: d.hearingDate,
    case_match: {
      status: d.caseMatch.status,
      case_id: d.caseMatch.caseId,
      candidates: d.caseMatch.candidates,
    },
    outcome: extracted(d.outcome),
    next_date: extracted(d.nextDate),
    next_purpose: extracted(d.purpose),
    directions: d.directions.map(extracted),
    tasks: d.tasks.map((t) => ({
      owner: extracted(t.owner),
      description: t.description,
      evidence: t.evidence,
    })),
    extraction_source: d.source,
    flags: d.flags,
  };
}

/** "the next date", "the purpose"…: what a voice correction changed, for the lawyer. */
export function changedLabel(changed: string[]): string {
  const names: Record<string, string> = {
    next_date: "the next date",
    next_purpose: "the purpose",
    outcome: "the outcome",
    tasks: "the tasks",
  };
  const said = changed.map((c) => names[c]).filter(Boolean);
  if (said.length === 0) return "the entry";
  return said.length === 1
    ? (said[0] as string)
    : `${said.slice(0, -1).join(", ")} and ${said.at(-1)}`;
}

/** A disposed case or reserved orders have no next date to fix. */
export function needsNextDate(outcome: Outcome | null) {
  return outcome !== "disposed" && outcome !== "order_reserved";
}

/**
 * Why "Confirm and save" is blocked, in the order the lawyer should fix them. Empty means the
 * entry can be saved. Ambiguous values are never guessed: the lawyer must settle them.
 */
export function saveBlockers(d: ReviewDraft): string[] {
  const out: string[] = [];
  if (!d.caseMatch.caseId) out.push("Choose which case this is.");
  if (!d.outcome.value || d.outcome.status === "ambiguous") out.push("Pick the outcome.");
  if (needsNextDate(d.outcome.value)) {
    if (!d.nextDate.value) out.push("Add the next date.");
    else if (d.nextDate.status === "ambiguous") out.push("The next date is unclear. Set it.");
  }
  if (d.tasks.some((t) => !t.owner.value)) out.push("Say who each task is for.");
  return out;
}

/** Shape the confirmed entry for POST /api/hearings. TODO(contract): use the generated type. */
export function toConfirmed(d: ReviewDraft) {
  return {
    case_id: d.caseMatch.caseId,
    hearing_date: d.hearingDate,
    outcome: d.outcome.value,
    next_date: needsNextDate(d.outcome.value) ? d.nextDate.value : null,
    next_purpose: d.purpose.value,
    directions: d.directions.flatMap((x) => (x.value ? [x.value] : [])),
    tasks: d.tasks.map((t) => ({ owner: t.owner.value, description: t.description })),
    raw_transcript: d.transcript,
    input_language: d.inputLanguage,
    extraction_source: d.source,
    corrections: d.corrections,
  };
}

/** Dates are always shown in full with the weekday and year (CLAUDE.md guardrail). */
export function longDate(iso: string) {
  return format(parseISO(iso), "EEEE, d MMMM yyyy");
}

export function selectedCase(d: ReviewDraft): CaseCandidate | null {
  return d.caseMatch.candidates.find((c) => c.case_id === d.caseMatch.caseId) ?? null;
}

/** The case the lawyer tapped on Today before recording. */
export interface TappedCase {
  id: string;
  caseNumber: string;
  title: string;
}

/**
 * Join the case the lawyer tapped on Today with the case the update itself names.
 * - The update names no case, or several: the tap is the match, the lawyer's own choice.
 *   Any other cases the words point at stay in the list to switch to.
 * - The update names the same case: nothing to ask.
 * - The update names a different case: neither wins. Both are offered, the tapped one
 *   first, and saving waits until the lawyer picks. Never attach to a case without asking.
 */
export function withChosenCase(draft: HearingDraft, tapped: TappedCase | undefined): HearingDraft {
  if (!tapped) return draft;
  const match = draft.case_match;
  if (match?.case_id === tapped.id) return draft;

  const mine: CaseCandidate = {
    case_id: tapped.id,
    case_number: tapped.caseNumber,
    title: tapped.title,
    score: 1,
  };
  const others = (match?.candidates ?? []).filter((c) => c.case_id !== tapped.id);

  if (match?.case_id) {
    const heard = others.find((c) => c.case_id === match.case_id) ?? {
      case_id: match.case_id,
      case_number: null,
      title: "The case named in the update",
      score: 0,
    };
    return {
      ...draft,
      case_match: { status: "ambiguous", case_id: null, candidates: [mine, heard] },
    };
  }
  return {
    ...draft,
    case_match: { status: "matched", case_id: tapped.id, candidates: [mine, ...others] },
  };
}

/**
 * After `withChosenCase`: the case the update names when it differs from the one the lawyer
 * tapped, so the confirm card can say why it is asking. Null when there is nothing to settle.
 */
export function caseConflict(
  draft: HearingDraft,
  tappedId: string | undefined,
): CaseCandidate | null {
  const match = draft.case_match;
  if (!tappedId || match?.status !== "ambiguous" || match.case_id) return null;
  const candidates = match.candidates ?? [];
  if (!candidates.some((c) => c.case_id === tappedId)) return null;
  return candidates.find((c) => c.case_id !== tappedId) ?? null;
}
