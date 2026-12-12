import type { NewCase } from "@/features/diary/diary";
import type { FieldStatus, NewCaseDraft, Schemas } from "@/lib/api/client";

/** One extracted value. Mirrors the server's `Extracted[T]`. */
export interface Value<T> {
  value?: T | null;
  status?: FieldStatus;
  evidence?: string | null;
  note?: string | null;
}

/** The new case as the screen shows it. */
export type IntakeDraft = NewCaseDraft;

/** What a tap on the new case opens: one party with their details, or one part of the file. */
export type EditTarget =
  | "petitioner"
  | "respondent"
  | "client"
  | "type"
  | "side"
  | "advocate"
  | "allegations"
  | "number"
  | "court"
  | "next"
  | "fees";

type FeeKey = "kind" | "appearance_fee_paise" | "total_paise";
type TopKey = Exclude<keyof IntakeDraft, "transcript" | "input_language" | "fee" | "contacts">;

/** What the lawyer set by hand, by field; fee parts as "fee.kind" and so on. */
export type Edits = Partial<Record<TopKey | `fee.${FeeKey}`, Value<unknown>>>;

export type Slot = "petitioner" | "respondent";

export const otherSlot = (slot: Slot): Slot =>
  slot === "petitioner" ? "respondent" : "petitioner";

/** Which party is ours, from the side we act for. Null: not heard. */
export function ourSlot(side: string | null | undefined): Slot | null {
  if (side === "petitioner" || side === "complainant") return "petitioner";
  if (side === "respondent" || side === "accused") return "respondent";
  return null;
}

/** The side we act for, in the words of that kind of case. */
export function sideOf(slot: Slot, criminal: boolean): Schemas["OurSide"] {
  if (!criminal) return slot;
  return slot === "petitioner" ? "complainant" : "accused";
}

/** What each party is called: a criminal complaint has a complainant and the accused. */
export function roles(side: string | null | undefined, caseType: string | null | undefined) {
  return side === "complainant" || side === "accused" || caseType === "criminal"
    ? { petitioner: "Complainant", respondent: "Accused" }
    : { petitioner: "Petitioner", respondent: "Respondent" };
}

const blank = (v: unknown) => v === null || v === undefined || (typeof v === "string" && !v);

/**
 * A value after the lawyer looked at it in a sheet and tapped to keep it. Theirs now, so
 * `ok` with no flag: unchanged it keeps the words it was heard from, changed it has none.
 * Left empty it is still not given (`missing`), never guessed.
 */
export function kept<T>(heard: Value<T> | undefined, value: T | null | undefined): Value<T> {
  const v = typeof value === "string" ? (value.trim() as T) : value;
  if (blank(v)) return { value: null, status: "missing" };
  if (heard?.value === v) return { value: v, status: "ok", evidence: heard?.evidence ?? null };
  return { value: v, status: "ok" };
}

/** The draft with the lawyer's own values on top; they outlast a later AI read of it. */
export function withEdits(draft: IntakeDraft, edits: Edits): IntakeDraft {
  const out = { ...draft, fee: { ...draft.fee } };
  for (const [key, v] of Object.entries(edits)) {
    if (key.startsWith("fee.")) (out.fee as Record<string, unknown>)[key.slice(4)] = v;
    else (out as Record<string, unknown>)[key] = v;
  }
  return out;
}

/** "98410 55555" → "+919841055555", the way the server keeps phones; else as typed. */
export function toE164(text: string): string {
  const t = text.trim();
  const d = t.replace(/\D/g, "");
  if (d.length === 10 && /^[6-9]/.test(d)) return `+91${d}`;
  if (d.length === 12 && d.startsWith("91")) return `+${d}`;
  if (d.length === 11 && d.startsWith("0")) return `+91${d.slice(1)}`;
  return t;
}

/** Typed, but not a number the server keeps: it would refuse the save (`e164` in schemas.py). */
export function badPhone(text: string): boolean {
  const t = text.trim();
  if (t === "") return false;
  if (!/^\+?[\d\s().-]+$/.test(t)) return true;
  const d = t.replace(/\D/g, "");
  if (t.startsWith("+"))
    return d.startsWith("91") ? d.length !== 12 : d.length < 8 || d.length > 15;
  return !/^([6-9]\d{9}|91\d{10}|0\d{10})$/.test(d);
}

/** "+919841055555" → "+91 98410 55555", for reading and for the field; else as kept. */
export function phoneText(e164: string | null | undefined): string | null {
  if (!e164) return null;
  const m = /^\+91(\d{5})(\d{5})$/.exec(e164);
  return m ? `+91 ${m[1]} ${m[2]}` : e164;
}

/** What the case file keeps: so many allegations, each of at most so many letters. */
export const ALLEGATIONS_MAX = 10;
export const ALLEGATION_LETTERS = 100;

/** Where the allegations were heard: their own field, or the matter until speech fills it. */
const allegationsField = (draft: IntakeDraft): Value<unknown> | undefined =>
  draft.allegations?.value ? draft.allegations : draft.category;

export const allegationsStatus = (draft: IntakeDraft) => allegationsField(draft)?.status ?? "ok";

/** One allegation a line, in the words said: "attacked, threatened, money back" is three. */
export function allegationsOf(draft: IntakeDraft): string[] {
  return (draft.allegations?.value ?? (draft.category?.value ?? "").split(","))
    .map((a) => a.trim())
    .filter(Boolean);
}

/** The allegations as the lawyer left them; words they came from in the matter go with them. */
export function allegationEdits(draft: IntakeDraft, lines: string[]): Edits {
  const list = lines.map((l) => l.trim()).filter(Boolean);
  const edits: Edits = { allegations: { value: list, status: "ok" } };
  if (!draft.allegations?.value) edits.category = { value: null, status: "missing" };
  return edits;
}

export const samePerson = (a: string | null | undefined, b: string | null | undefined) =>
  !!a && !!b && a.trim().toLowerCase() === b.trim().toLowerCase();

/** Who the client is when that isn't the party itself ("his brother Vishnu came"). */
export function clientApart(draft: IntakeDraft): string | null {
  const name = draft.client_name?.value?.trim();
  const ours = ourSlot(draft.our_side?.value);
  return name && !(ours && samePerson(name, draft[ours]?.value)) ? name : null;
}

/** The fee as the card shows it: one amount, fixed for the case or charged as it goes. */
export function feeShown(draft: IntakeDraft) {
  const fee = draft.fee;
  const each = fee?.appearance_fee_paise;
  const total = fee?.total_paise;
  const kind = fee?.kind?.value ?? (each?.value != null ? ("per_appearance" as const) : null);
  const amount = kind === "per_appearance" ? each : kind ? total : (total ?? each);
  return {
    kind,
    /** Fixed: one amount for the whole case. Variable: each hearing, or stage by stage. */
    way: kind === null ? null : kind === "fixed" ? ("fixed" as const) : ("variable" as const),
    amount: amount as Value<number> | undefined,
    per:
      kind === "per_appearance"
        ? "each hearing"
        : kind === "per_stage"
          ? "in all, paid by stage"
          : kind === "fixed"
            ? "for the whole case"
            : null,
    /** A second amount said as well ("40,000 in all, 1,500 each hearing"). */
    also:
      kind === "per_appearance" && total?.value != null
        ? { paise: total.value, per: "in all" }
        : kind !== null && kind !== "per_appearance" && each?.value != null
          ? { paise: each.value, per: "each hearing" }
          : null,
  };
}

/**
 * Fixed or variable ticked on the card. The amount heard stays the amount: it moves to the
 * kind now ticked, unless an amount of that kind was heard too.
 */
export function feeWay(draft: IntakeDraft, way: "fixed" | "variable"): Edits {
  const shown = feeShown(draft);
  if (shown.way === way) return { "fee.kind": kept(draft.fee?.kind, shown.kind) };
  const to = way === "fixed" ? "total_paise" : "appearance_fee_paise";
  const from = way === "fixed" ? "appearance_fee_paise" : "total_paise";
  const edits: Edits = {
    "fee.kind": kept(draft.fee?.kind, way === "fixed" ? "fixed" : "per_appearance"),
  };
  if (draft.fee?.[to]?.value == null && draft.fee?.[from]?.value != null) {
    edits[`fee.${to}`] = draft.fee[from];
    edits[`fee.${from}`] = { value: null, status: "missing" };
  }
  return edits;
}

/**
 * What stops the case being filed, and which sheet fixes it. Null: ready to file. The case
 * number never does: a new matter has none until it is filed in court.
 */
export function fileBlocker(draft: IntakeDraft): { text: string; target: EditTarget } | null {
  const has = (v: Value<string> | undefined) => !!v?.value?.trim();
  if (!has(draft.petitioner))
    return { text: "Add the petitioner to file it", target: "petitioner" };
  if (!has(draft.respondent))
    return { text: "Add the respondent to file it", target: "respondent" };
  const allegations = allegationsOf(draft);
  if (
    allegations.length > ALLEGATIONS_MAX ||
    allegations.some((a) => a.length > ALLEGATION_LETTERS)
  )
    return { text: "Shorten the allegations to file it", target: "allegations" };
  return null;
}

/**
 * The fee as the case file keeps it, or null when no amount was said. Every amount said is
 * kept. An amount "each hearing" is a per-appearance fee even if the kind wasn't said. Where
 * the kind isn't said, or doesn't fit the amount ("fixed", but only an amount each hearing),
 * it is filed without one: nothing is charged until the lawyer sets it on the case.
 */
export function feeToFile(draft: IntakeDraft): Schemas["FeeAgreementIn"] | null {
  const amount = (v: Value<number> | undefined) => (v?.value && v.value > 0 ? v.value : null);
  const each = amount(draft.fee?.appearance_fee_paise);
  const total = amount(draft.fee?.total_paise);
  if (each === null && total === null) return null;
  const kind = draft.fee?.kind?.value ?? (each !== null ? "per_appearance" : null);
  const fits = kind === "per_appearance" ? each !== null : total !== null;
  return { kind: fits ? kind : null, appearance_fee_paise: each, total_paise: total };
}

/**
 * The case as POST /api/cases takes it (useAddCase). Only what the lawyer said or set goes
 * in; the client is our party when no other name was heard, and the messages language
 * starts at Tamil, as on the File a case form, until one is said. An advance is a payment
 * only when it was said (or set) to be paid.
 */
export function toNewCase(draft: IntakeDraft): NewCase {
  const ours = ourSlot(draft.our_side?.value);
  const text = (v: Value<string> | undefined) => v?.value?.trim() ?? "";
  return {
    caseNumber: text(draft.case_number),
    petitioner: text(draft.petitioner),
    respondent: text(draft.respondent),
    // The matter's words are filed as the allegations, unless both were heard.
    category: draft.allegations?.value ? text(draft.category) : "",
    allegations: allegationsOf(draft),
    courtName: text(draft.court_name),
    courtHall: text(draft.court_hall),
    clientName: text(draft.client_name) || (ours ? text(draft[ours]) : ""),
    clientPhone: text(draft.client_phone),
    clientLanguage: draft.client_language?.value ?? "ta",
    nextDate: draft.next_date?.value ?? null,
    ourSide: draft.our_side?.value ?? null,
    caseType: draft.case_type?.value ?? null,
    oppositePartyPhone: text(draft.opposite_party_phone),
    oppositeAdvocate: text(draft.opposite_advocate),
    oppositeAdvocatePhone: text(draft.opposite_advocate_phone),
    fee: feeToFile(draft),
    advancePaise: draft.advance_paise?.value ?? null,
    advancePaid: draft.advance_status?.value === "paid",
    contacts: (draft.contacts ?? []).flatMap((c) => {
      const name = text(c.name);
      const phone = text(c.phone);
      return name || phone
        ? [
            {
              name: name || null,
              role: c.role?.value ?? "other",
              relation: text(c.relation) || null,
              phone: phone || null,
            },
          ]
        : [];
    }),
  };
}
