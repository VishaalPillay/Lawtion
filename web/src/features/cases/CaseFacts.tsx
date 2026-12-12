import { Pencil, Phone, Plus } from "lucide-react";
import { useState } from "react";
import { SectionTitle } from "@/components/layout/SectionTitle";
import { otherSlot, ourSlot, roles, type Slot } from "@/features/capture/intakeEdits";
import { rupees } from "@/features/capture/intent";
import type { CaseContact, DiaryCase } from "@/features/diary/diary";
import { LANGUAGES } from "@/features/messages/compose";
import { displayPhone } from "@/features/messages/whatsapp";
import { feeNote, feeText } from "@/features/money/CaseMoney";
import { cn } from "@/lib/utils";
import { type CaseEdit, CaseEditSheet } from "./CaseEditSheet";
import { partiesOf } from "./caseEdits";

const CASE_TYPE: Record<NonNullable<DiaryCase["caseType"]>, string> = {
  civil: "Civil",
  criminal: "Criminal",
  family: "Family",
};

const ROLE: Record<CaseContact["role"], string> = {
  family: "Family",
  surety: "Surety",
  witness: "Witness",
  other: "Contact",
};

interface Fact {
  key: string;
  label: string;
  /** Empty: said plainly to be missing, never left out. */
  value: string;
  /** A quieter second line: "Your side", "Not paid yet". */
  note?: string;
  /** E.164: shown under the value, with a way to call. */
  phone?: string;
  /** What a tap adds or changes, read out; "the court" from the label unless given. */
  what?: string;
  /** The form a tap opens. */
  edit: CaseEdit;
}

/**
 * One line of the file: what it is on the left, what is on record on the right. The whole line
 * is the button that adds or corrects it; calling them is its own.
 */
function Row({ fact, onEdit }: { fact: Fact; onEdit: (edit: CaseEdit) => void }) {
  const Icon = fact.value ? Pencil : Plus;
  return (
    <div className="relative flex gap-4 border-t border-line py-3.5 has-[[data-edit]:active]:bg-surface">
      <dt className="w-[104px] shrink-0 text-[15px] leading-[1.6] font-medium text-ink-dim">
        {fact.label}
      </dt>
      <dd className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="flex items-center gap-3">
          <span
            className={cn(
              "min-w-0 flex-1 text-[17px] leading-[1.45] break-words",
              fact.value ? "font-medium" : "text-ink-dim",
            )}
          >
            {fact.value || "Not added yet"}
          </span>
          <button
            type="button"
            data-edit
            aria-label={`${fact.value ? "Change" : "Add"} ${fact.what ?? `the ${fact.label.toLowerCase()}`}`}
            onClick={() => onEdit(fact.edit)}
            className="flex size-6 shrink-0 items-center justify-end outline-none after:absolute after:inset-0 after:rounded-[12px] focus-visible:after:ring-2 focus-visible:after:ring-ink"
          >
            <Icon
              aria-hidden="true"
              className={fact.value ? "size-4 text-ink-dim" : "size-5 text-ember"}
            />
          </button>
        </span>
        {fact.note && (
          <span className="text-[15px] leading-[1.45] font-medium text-ink-dim">{fact.note}</span>
        )}
        {fact.phone && (
          // The number keeps a line of its own, so it never breaks in two beside the buttons.
          <span className="flex items-center justify-between gap-3 text-[15px] leading-[1.45] font-medium whitespace-nowrap text-ink-dim">
            {displayPhone(fact.phone)}
            <a
              href={`tel:${fact.phone}`}
              aria-label={`Call ${fact.value || "them"}, ${fact.label.toLowerCase()}`}
              className="relative z-[1] flex size-12 shrink-0 items-center justify-center rounded-full border border-line bg-pill text-ink"
            >
              <Phone aria-hidden="true" className="size-5" />
            </a>
          </span>
        )}
      </dd>
    </div>
  );
}

/** Everything the file holds about the case, in the order the new-case card asks for it. */
function factsOf(c: DiaryCase): Fact[] {
  const named = roles(c.ourSide, c.caseType);
  const ours = ourSlot(c.ourSide);
  const parties = partiesOf(c);
  const party = (slot: Slot): Fact => ({
    key: slot,
    label: named[slot],
    value: parties[slot],
    note: ours === slot ? "Your side" : undefined,
    phone: ours !== null && slot === otherSlot(ours) ? c.oppositePartyPhone : undefined,
    edit: slot,
  });
  const facts: Fact[] = [
    { key: "number", label: "Case number", value: c.caseNumber, edit: "number" },
    {
      key: "type",
      label: "Case type",
      value: c.caseType ? CASE_TYPE[c.caseType] : "",
      edit: "type",
    },
    // Only when one is on record: what a new case is about is kept as its allegations.
    ...(c.category
      ? [{ key: "matter", label: "Matter", value: c.category, edit: "matter" as const }]
      : []),
    {
      key: "allegations",
      label: "Allegations",
      value: c.allegations.join(", "),
      edit: "allegations",
    },
    party("petitioner"),
    party("respondent"),
  ];
  // Neither party is marked as ours: say it is the side that is missing.
  if (ours === null) {
    facts.push({
      key: "side",
      label: "You act for",
      value: c.ourSide === "other" ? "Another party" : "",
      what: "who you act for",
      edit: "side",
    });
  }
  const advance = c.advancePaise;
  const given = -c.money
    .filter((m) => m.kind === "payment" && m.note === "Advance")
    .reduce((sum, m) => sum + m.amountPaise, 0);
  let advanceNote: string | undefined;
  if (advance && c.advancePaid) {
    // Raised after it was paid: say how much of it has come, not that all of it has.
    advanceNote = given > 0 && given < advance ? `${rupees(given)} of it paid` : "Paid";
  } else if (advance && !c.paidPaise) {
    // Other payments may have covered it: then say nothing rather than guess.
    advanceNote = "Not paid yet";
  }
  facts.push(
    {
      key: "advocate",
      label: "Opposing advocate",
      value: c.oppositeAdvocate,
      phone: c.oppositeAdvocatePhone,
      edit: "advocate",
    },
    { key: "court", label: "Court", value: c.courtName, edit: "court" },
    { key: "hall", label: "Hall", value: c.courtHall, edit: "court" },
    { key: "fee", label: "Fee", value: feeText(c.fee), note: feeNote(c.fee), edit: "fees" },
    {
      key: "advance",
      label: "Advance",
      value: advance ? rupees(advance) : "",
      note: advanceNote,
      edit: "advance",
    },
  );
  for (const p of c.contacts) {
    facts.push({
      key: p.id,
      label: p.relation || ROLE[p.role],
      value: p.name,
      phone: p.phone,
      what: p.name ? `${p.name}'s details` : "their name",
      edit: { contact: p },
    });
  }
  return facts;
}

/** Who the client is: the one who gets the messages and pays. */
function clientOf(c: DiaryCase): Fact[] {
  const language = LANGUAGES.find((l) => l.value === c.clientLanguage)?.name;
  const facts: Fact[] = [
    {
      key: "client",
      label: "Client",
      value: c.clientName,
      what: "the client's name",
      note: c.clientName || c.clientPhone ? `Updates in ${language}` : undefined,
      phone: c.clientPhone,
      edit: "client",
    },
  ];
  if (!c.clientPhone) {
    facts.push({
      key: "phone",
      label: "Phone",
      value: "",
      what: "the client's phone",
      edit: "client",
    });
  }
  return facts;
}

/**
 * The whole file at a glance: the client, then its number, the kind of case and what it is
 * about, both parties, the advocate opposite, the court, the fee and advance agreed, and anyone
 * else in it. Every detail always has its line; one that is not on record says so, never a
 * guess. A tap on any line adds or corrects it.
 */
export function CaseFacts({ c }: { c: DiaryCase }) {
  const [edit, setEdit] = useState<CaseEdit | null>(null);
  return (
    <>
      {[
        { title: "Client", facts: clientOf(c) },
        { title: "Case details", facts: factsOf(c) },
      ].map(({ title, facts }) => (
        <section key={title} aria-label={title} className="mt-8">
          <SectionTitle title={title} />
          <dl className="border-b border-line">
            {facts.map((f) => (
              <Row key={f.key} fact={f} onEdit={setEdit} />
            ))}
          </dl>
        </section>
      ))}
      <CaseEditSheet c={c} edit={edit} onClose={() => setEdit(null)} />
    </>
  );
}
