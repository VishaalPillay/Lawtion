import type { NewCase } from "@/features/diary/diary";
import type { FieldStatus, NewCaseDraft, Schemas } from "@/lib/api/client";

/** One extracted value. Mirrors the server's `Extracted[T]`. */
export interface Value<T> {
  value?: T | null;
  status?: FieldStatus;
  evidence?: string | null;
  note?: string | null;
}

/**
 * The new case as the screen shows it. The other side's advocate and their phone are not in
 * the server's contract yet (Vishaal is adding them to `NewCaseDraft` under these names); read
 * when present, so they fill in by themselves once the server sends them.
 */
export type IntakeDraft = NewCaseDraft & {
  opposite_advocate?: Value<string>;
  opposite_advocate_phone?: Value<string>;
};

/** What a tap on the new case opens: one party, or one line of facts. */
export type EditTarget =
  | "petitioner"
  | "respondent"
  | "client"
  | "opposing"
  | "case"
  | "court"
  | "next"
  | "fees";

type FeeKey = "kind" | "appearance_fee_paise" | "total_paise";
type TopKey = Exclude<keyof IntakeDraft, "transcript" | "input_language" | "fee" | "contacts">;

/** What the lawyer set by hand, by field; fee parts as "fee.kind" and so on. */
export type Edits = Partial<Record<TopKey | `fee.${FeeKey}`, Value<unknown>>>;

export type Slot = "petitioner" | "respondent";

/** Which party is ours, from the side we act for. Null: not heard. */
export function ourSlot(side: string | null | undefined): Slot | null {
  if (side === "petitioner" || side === "complainant") return "petitioner";
  if (side === "respondent" || side === "accused") return "respondent";
  return null;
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

/** "+919841055555" → "+91 98410 55555", for reading and for the field; else as kept. */
export function phoneText(e164: string | null | undefined): string | null {
  if (!e164) return null;
  const m = /^\+91(\d{5})(\d{5})$/.exec(e164);
  return m ? `+91 ${m[1]} ${m[2]}` : e164;
}

/** What stops the case being filed, and which sheet fixes it. Null: ready to file. */
export function fileBlocker(draft: IntakeDraft): { text: string; target: EditTarget } | null {
  const has = (v: Value<string> | undefined) => !!v?.value?.trim();
  if (!has(draft.petitioner))
    return { text: "Add the petitioner to file it", target: "petitioner" };
  if (!has(draft.respondent))
    return { text: "Add the respondent to file it", target: "respondent" };
  if (!has(draft.case_number)) return { text: "Add the case number to file it", target: "case" };
  return null;
}

/**
 * The fee as the case file keeps it, or null when there is no complete one to keep. An amount
 * "each hearing" is a per-appearance fee even if the kind wasn't said; a total with no kind
 * is not filed (fixed or per stage is the lawyer's to say).
 */
export function feeToFile(draft: IntakeDraft): Schemas["FeeAgreementIn"] | null {
  const fee = draft.fee;
  const each = fee?.appearance_fee_paise?.value ?? null;
  const total = fee?.total_paise?.value ?? null;
  const kind = fee?.kind?.value ?? (each != null ? "per_appearance" : null);
  if (kind === "per_appearance") {
    return each != null && each > 0
      ? { kind, appearance_fee_paise: each, total_paise: null }
      : null;
  }
  if (kind && total != null && total > 0) {
    return { kind, appearance_fee_paise: null, total_paise: total };
  }
  return null;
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
    category: text(draft.category),
    courtName: text(draft.court_name),
    courtHall: text(draft.court_hall),
    clientName: text(draft.client_name) || (ours ? text(draft[ours]) : ""),
    clientPhone: text(draft.client_phone),
    clientLanguage: draft.client_language?.value ?? "ta",
    nextDate: draft.next_date?.value ?? null,
    ourSide: draft.our_side?.value ?? null,
    caseType: draft.case_type?.value ?? null,
    oppositeAdvocate: text(draft.opposite_advocate),
    oppositeAdvocatePhone: text(draft.opposite_advocate_phone),
    fee: feeToFile(draft),
    advancePaise: draft.advance_paise?.value ?? null,
    advancePaid: draft.advance_status?.value === "paid",
    contacts: (draft.contacts ?? []).flatMap((c) => {
      const name = text(c.name);
      return name
        ? [
            {
              name,
              role: c.role?.value ?? "other",
              relation: text(c.relation) || null,
              phone: text(c.phone) || null,
            },
          ]
        : [];
    }),
  };
}
