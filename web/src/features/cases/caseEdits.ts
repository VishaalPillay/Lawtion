import {
  type Edits,
  type IntakeDraft,
  ourSlot,
  type Slot,
  samePerson,
} from "@/features/capture/intakeEdits";
import type { DiaryCase } from "@/features/diary/diary";
import type { Schemas } from "@/lib/api/client";

/** Both parties; an older kept copy has only the title. */
export function partiesOf(c: DiaryCase): Record<Slot, string> {
  const [first = "", second = ""] = c.title.split(" vs ");
  return { petitioner: c.petitioner || first, respondent: c.respondent || second };
}

/**
 * Which party to show as ours. The lawyer's own word when they have given it; until then the
 * one party whose name is the client's, marked as not confirmed so the page asks. Null when
 * neither or both could be.
 */
export function shownSide(c: DiaryCase): { ours: Slot | null; confirmed: boolean } {
  const said = ourSlot(c.ourSide);
  if (said || c.ourSide) return { ours: said, confirmed: true };
  const parties = partiesOf(c);
  const first = samePerson(c.clientName, parties.petitioner);
  const second = samePerson(c.clientName, parties.respondent);
  if (first === second) return { ours: null, confirmed: false };
  return { ours: first ? "petitioner" : "respondent", confirmed: false };
}

/** The saved case in the shape the new-case forms edit, so both screens ask the same way. */
export function draftOf(c: DiaryCase): IntakeDraft {
  const on = <T>(value: T | "" | null | undefined) =>
    value ? { value, status: "ok" as const } : { value: null, status: "missing" as const };
  const parties = partiesOf(c);
  const client = !!(c.clientName || c.clientPhone);
  return {
    transcript: "",
    input_language: "en",
    case_number: on(c.caseNumber),
    petitioner: on(parties.petitioner),
    respondent: on(parties.respondent),
    category: on(c.category),
    court_name: on(c.courtName),
    court_hall: on(c.courtHall),
    our_side: on(c.ourSide),
    case_type: on(c.caseType),
    client_name: on(c.clientName),
    client_phone: on(c.clientPhone),
    // With no client yet, messages start at Tamil, as on a new case.
    client_language: on(client ? c.clientLanguage : "ta"),
    opposite_advocate: on(c.oppositeAdvocate),
    opposite_advocate_phone: on(c.oppositeAdvocatePhone),
    opposite_party_phone: on(c.oppositePartyPhone),
    allegations: on(c.allegations),
  };
}

type Patch = Schemas["CasePatch"];

/** Only what the lawyer changed, as PATCH /api/cases/{id} takes it. Null: nothing did. */
export function patchOf(c: DiaryCase, edits: Edits): Patch | null {
  const before = draftOf(c);
  const patch: Record<string, unknown> = {};
  for (const [key, edit] of Object.entries(edits)) {
    const was =
      (before as unknown as Record<string, { value?: unknown } | undefined>)[key]?.value ?? null;
    const now = edit?.value ?? null;
    if (JSON.stringify(now) !== JSON.stringify(was)) patch[key] = now;
  }
  if (!c.clientName && !c.clientPhone) {
    // No client on record yet: their name, sent even when it isn't known, is what adds them.
    if (patch.client_name || patch.client_phone) {
      patch.client_name ??= null;
      patch.client_language = edits.client_language?.value ?? "ta";
    } else delete patch.client_language;
  }
  return Object.keys(patch).length > 0 ? (patch as Patch) : null;
}
