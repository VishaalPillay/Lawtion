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
  /** Which field each flag is about, as the server says (`warnings`); null: the whole entry. */
  flagFields?: Record<string, string | null>;
  source: Schemas["ExtractionSource"];
  corrections: Correction[];
  /**
   * What the last spoken correction changed, for the highlighter on the card: "outcome",
   * "nextDate", "purpose", "task:<id>", "direction:<id>". Cleared by the next tap edit.
   */
  amended: string[];
}

export type CorrectionResult = Schemas["CorrectionResult"];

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
    flagFields: Object.fromEntries((draft.warnings ?? []).map((w) => [w.text, w.field ?? null])),
    source: draft.extraction_source ?? "rules",
    corrections: [],
    amended: [],
  };
}

/**
 * The card's working copy back as a HearingDraft, for POST /api/drafts/correct: the server
 * corrects what the lawyer sees now, tap edits included.
 */
export function toDraft(d: ReviewDraft): HearingDraft {
  const raw = <T>(f: Field<T>) => ({
    value: f.value,
    status: f.status,
    evidence: f.evidence,
    note: f.note,
  });
  return {
    transcript: d.transcript,
    input_language: d.inputLanguage,
    hearing_date: d.hearingDate,
    case_match: {
      status: d.caseMatch.status,
      case_id: d.caseMatch.caseId,
      candidates: d.caseMatch.candidates,
    },
    outcome: raw(d.outcome),
    next_date: raw(d.nextDate),
    next_purpose: raw(d.purpose),
    directions: d.directions.map(raw),
    tasks: d.tasks.map((t) => ({
      owner: raw(t.owner),
      description: t.description,
      evidence: t.evidence,
    })),
    extraction_source: d.source,
    flags: d.flags,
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
  | { type: "voice"; sent: HearingDraft; result: CorrectionResult }
  /** Put the card back exactly as it was (Undo after a spoken fix). */
  | { type: "restore"; draft: ReviewDraft };

function audit(d: ReviewDraft, fieldName: string, from: unknown, to: unknown): ReviewDraft {
  return {
    ...d,
    corrections: [...d.corrections, { field: fieldName, from, to, at: new Date().toISOString() }],
  };
}

export function reviewReducer(state: ReviewDraft, a: DraftAction): ReviewDraft {
  if (a.type === "voice") return applyCorrection(state, a.sent, a.result);
  if (a.type === "restore") return a.draft;
  // A tap edit is the lawyer's own: the highlighter from the last spoken fix comes off.
  const d = state.amended.length ? { ...state, amended: [] } : state;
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
  }
}

const taskKey = (t: { owner: { value?: TaskOwner | null }; description: string }) =>
  `${t.owner.value ?? ""}|${t.description.trim().toLowerCase()}`;
const directionKey = (x: { value?: string | null }) => (x.value ?? "").trim().toLowerCase();

/** Items in `after` but not in `before`, and the other way round, counting repeats. */
function listDiff<T>(before: T[], after: T[], key: (x: T) => string) {
  const left = [...before];
  const added: T[] = [];
  for (const item of after) {
    const i = left.findIndex((x) => key(x) === key(item));
    if (i >= 0) left.splice(i, 1);
    else added.push(item);
  }
  return { added, removed: left };
}

/** Drop the first item of `list` that matches each of `gone`. */
function without<T, G>(list: T[], gone: G[], keyT: (x: T) => string, keyG: (x: G) => string) {
  const out = [...list];
  for (const g of gone) {
    const i = out.findIndex((x) => keyT(x) === keyG(g));
    if (i >= 0) out.splice(i, 1);
  }
  return out;
}

/**
 * Apply a spoken correction from POST /api/drafts/correct. Only the fields the server lists in
 * `changed` are touched; everything else stays exactly as the lawyer has it. Task and
 * direction changes are worked out against the draft that was sent, so a tap edit made while
 * the request was out is kept. Nothing is saved: the lawyer still has to tap Confirm.
 */
export function applyCorrection(
  d: ReviewDraft,
  sent: HearingDraft,
  result: CorrectionResult,
): ReviewDraft {
  const changed = new Set(result.understood === false ? [] : (result.changed ?? []));
  if (changed.size === 0) return d;
  const next = result.draft;
  let out: ReviewDraft = { ...d, amended: [] };
  const amended: string[] = [];

  if (changed.has("outcome")) {
    const outcome = field(next.outcome);
    out = audit({ ...out, outcome }, "outcome", d.outcome.value, outcome.value);
    amended.push("outcome");
  }
  if (changed.has("next_date")) {
    const nextDate = field(next.next_date);
    out = audit({ ...out, nextDate }, "next_date", d.nextDate.value, nextDate.value);
    amended.push("nextDate");
  }
  if (changed.has("next_purpose")) {
    const purpose = field(next.next_purpose);
    out = audit({ ...out, purpose }, "next_purpose", d.purpose.value, purpose.value);
    amended.push("purpose");
  }
  if (changed.has("tasks")) {
    const { added, removed } = listDiff(sent.tasks ?? [], next.tasks ?? [], taskKey);
    const fresh: Task[] = added.map((t) => ({
      id: nextId("task"),
      owner: field(t.owner),
      description: t.description,
      evidence: t.evidence ?? null,
    }));
    const tasks = [...without(out.tasks, removed, taskKey, taskKey), ...fresh];
    const show = (t: { owner: { value?: TaskOwner | null }; description: string }) => ({
      owner: t.owner.value ?? null,
      description: t.description,
    });
    out = { ...out, tasks };
    for (const t of removed) out = audit(out, "tasks", show(t), null);
    for (const t of fresh) out = audit(out, "tasks", null, show(t));
    amended.push(...fresh.map((t) => `task:${t.id}`));
  }
  if (changed.has("directions")) {
    const { added, removed } = listDiff(sent.directions ?? [], next.directions ?? [], directionKey);
    const fresh: Direction[] = added.map((x) => ({ ...field(x), id: nextId("direction") }));
    const directions = [...without(out.directions, removed, directionKey, directionKey), ...fresh];
    out = { ...out, directions };
    for (const x of removed) out = audit(out, "directions", x.value ?? null, null);
    for (const x of fresh) out = audit(out, "directions", null, x.value);
    amended.push(...fresh.map((x) => `direction:${x.id}`));
  }
  return { ...out, amended };
}

/** Plain names for what a spoken correction changed, for the card to say back. */
export const CHANGED_LABELS: Record<string, string> = {
  outcome: "outcome",
  next_date: "next date",
  next_purpose: "purpose",
  tasks: "tasks",
  directions: "court directions",
};

/** A disposed case or reserved orders have no next date to fix. */
export function needsNextDate(outcome: Outcome | null) {
  return outcome !== "disposed" && outcome !== "order_reserved";
}

/**
 * Which field an extraction warning is about. The server writes them as sentences that name
 * the field (server/src/lawtion/extraction: rules.py, combine.py, merge.py, grounding.py);
 * "AI suggested <date> …" is always the next date. Anything else (say "AI check unavailable")
 * is about the whole entry.
 */
const FLAG_FIELDS: [RegExp, string][] = [
  [/\bnext dates?\b|^AI suggested\b/i, "next_date"],
  [/\bnext purpose\b/i, "next_purpose"],
  [/\boutcome\b/i, "outcome"],
];

export function flagField(flag: string): string | null {
  return FLAG_FIELDS.find(([pattern]) => pattern.test(flag))?.[1] ?? null;
}

/**
 * The warnings still worth showing. Once the lawyer has set a field, by tapping or by voice,
 * its warning has been answered: "Year not said for the next date" is stale after they pick
 * the date. The field's own badge still says if anything about the new value is unsure.
 * Undo puts the correction back off the list, and the warning returns with it.
 */
export function openFlags(d: ReviewDraft): string[] {
  const settled = new Set(d.corrections.map((c) => c.field));
  return d.flags.filter((flag) => {
    // The server names the field; the wording match is only for drafts kept from before.
    const field =
      d.flagFields && flag in d.flagFields ? (d.flagFields[flag] ?? null) : flagField(flag);
    return field === null || !settled.has(field);
  });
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
    case_number: tapped.caseNumber || null,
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
