import { CircleAlert, Mic } from "lucide-react";
import type { ReactNode } from "react";
import { Stamp } from "@/components/law/Stamp";
import { PrimaryButton } from "@/components/ui/PillButton";
import { longDate } from "@/features/confirm/draft";
import { FieldStatusBadge } from "@/features/confirm/FieldStatusBadge";
import type { FieldStatus, NewCaseDraft, PaymentDraft } from "@/lib/api/client";
import { rupees } from "./intent";
import { HeardWords, ResultHeader } from "./ResultHeader";

/** One extracted value as the card shows it. Mirrors the server's `Extracted[T]`. */
interface Value<T> {
  value?: T | null;
  status?: FieldStatus;
  note?: string | null;
}

const LANGUAGE: Record<string, string> = { en: "English", ta: "Tamil", hi: "Hindi" };
const CASE_TYPE: Record<string, string> = {
  criminal: "Criminal",
  civil: "Civil",
  family: "Family",
};
const SIDE: Record<string, string> = {
  petitioner: "Petitioner",
  respondent: "Respondent",
  complainant: "Complainant",
  accused: "Accused",
  other: "Other",
};
const FEE_KIND: Record<string, string> = {
  per_appearance: "Per appearance",
  per_stage: "By stage",
  fixed: "Fixed fee",
};
const ADVANCE_STATUS: Record<string, string> = {
  paid: "Paid",
  not_paid: "Not paid yet",
  not_said: "Not clear",
};
const METHOD: Record<string, string> = {
  cash: "Cash",
  upi: "UPI",
  bank: "Bank transfer",
  cheque: "Cheque",
  other: "Other",
};

const shown = <T,>(v: Value<T> | undefined, label: (x: T) => string = String): string | null =>
  v?.value == null ? null : label(v.value);

/**
 * A field row: value on top, what it is underneath, its honesty status on the right. Read
 * only for now: fixing and saving arrive with the new-case and payment routes.
 */
function Row({
  label,
  field,
  text,
  missingText = "Not heard",
  optional = false,
}: {
  label: string;
  field: Value<unknown> | undefined;
  text: string | null;
  missingText?: string;
  /** Normal to be missing (a case number before filing): no red tag. */
  optional?: boolean;
}) {
  const status = field?.status ?? "missing";
  return (
    <li className="flex min-h-16 items-center gap-3 border-t border-line py-3">
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className={text ? "text-lg font-medium" : "text-lg font-medium text-ink-dim"}>
          {text ?? missingText}
        </span>
        <span className="text-[15px] leading-[1.45] font-medium text-ink-dim">
          {label}
          {field?.note ? ` · ${field.note}` : ""}
        </span>
      </span>
      {!(optional && status === "missing") && <FieldStatusBadge status={status} />}
    </li>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-6">
      <h2 className="mb-2 text-[21px] leading-[1.2] font-display">{title}</h2>
      <ul>{children}</ul>
    </section>
  );
}

const SEVERITY: FieldStatus[] = ["ok", "inferred", "ambiguous", "missing"];

/** Two values shown on one line carry the less certain status of the two. */
function worse(a: Value<unknown> | undefined, b: Value<unknown> | undefined): FieldStatus {
  const rank = (v: Value<unknown> | undefined) => SEVERITY.indexOf(v?.status ?? "missing");
  return SEVERITY[Math.max(rank(a), rank(b))] ?? "missing";
}

/** Nothing could be read: say so plainly instead of a wall of red tags with no reason. */
function nothingRead(fields: (Value<unknown> | undefined)[]) {
  return fields.every((f) => f?.value == null);
}

function Frame({
  title,
  lead,
  transcript,
  empty,
  onEditWords,
  onClose,
  onSpeakAgain,
  children,
}: {
  title: string;
  lead: string;
  transcript: string;
  empty: boolean;
  onEditWords: () => void;
  onClose: () => void;
  onSpeakAgain: () => void;
  children: ReactNode;
}) {
  return (
    <main className="mx-auto flex min-h-svh max-w-md flex-col px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+24px)]">
      <ResultHeader
        title={title}
        lead={lead}
        onEditWords={onEditWords}
        onClose={onClose}
        aside={
          <Stamp tilt={6} className="mt-2">
            Draft
          </Stamp>
        }
      />
      <HeardWords transcript={transcript} />
      <p className="mt-5 flex gap-2 rounded-[28px] bg-caution/10 p-5 text-[15px] leading-[1.45] font-medium">
        <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-caution" />
        {empty
          ? "Couldn't read the details from these words yet. Saving from the mic arrives in the next update; nothing has been saved."
          : "Saving this from the mic arrives in the next update. Nothing has been saved."}
      </p>
      {children}
      <div className="mt-auto pt-8">
        <PrimaryButton onClick={onSpeakAgain}>
          <span className="flex items-center gap-2">
            <Mic aria-hidden="true" className="size-5" />
            Speak again
          </span>
        </PrimaryButton>
      </div>
    </main>
  );
}

interface PreviewProps {
  onEditWords: () => void;
  onClose: () => void;
  onSpeakAgain: () => void;
}

/** "New case, Murugan against Selvam…": the case file the mic would open. */
export function IntakePreview({ draft, ...frame }: PreviewProps & { draft: NewCaseDraft }) {
  const parties =
    draft.petitioner?.value || draft.respondent?.value
      ? `${draft.petitioner?.value ?? "?"} vs ${draft.respondent?.value ?? "?"}`
      : null;
  const fee = draft.fee;
  const empty = nothingRead([
    draft.petitioner,
    draft.respondent,
    draft.client_name,
    draft.client_phone,
    draft.case_type,
    draft.case_number,
    draft.next_date,
    fee?.total_paise,
    fee?.appearance_fee_paise,
    draft.advance_paise,
    draft.advance_status,
  ]);
  return (
    <Frame
      title="New case"
      lead="The case file from what you said. Check every line."
      transcript={draft.transcript}
      empty={empty}
      {...frame}
    >
      <Section title="The case">
        <Row
          label="Parties"
          field={{ value: parties, status: worse(draft.petitioner, draft.respondent) }}
          text={parties}
        />
        <Row
          label="We act for"
          field={draft.our_side}
          text={shown(draft.our_side, (s) => SIDE[s] ?? s)}
        />
        <Row
          label="Case type"
          field={draft.case_type}
          text={shown(draft.case_type, (t) => CASE_TYPE[t] ?? t)}
        />
        <Row label="Matter" field={draft.category} text={shown(draft.category)} />
        <Row
          label="Case number"
          field={draft.case_number}
          text={shown(draft.case_number)}
          missingText="Not filed yet"
          optional
        />
        <Row
          label="Court"
          field={draft.court_name}
          text={
            [draft.court_name?.value, draft.court_hall?.value && `Hall ${draft.court_hall.value}`]
              .filter(Boolean)
              .join(", ") || null
          }
          optional
        />
        <Row
          label="Next date"
          field={draft.next_date}
          text={shown(draft.next_date, longDate)}
          optional
        />
      </Section>

      <Section title="The client">
        <Row label="Name" field={draft.client_name} text={shown(draft.client_name)} />
        <Row label="Phone" field={draft.client_phone} text={shown(draft.client_phone)} />
        <Row
          label="Messages in"
          field={draft.client_language}
          text={shown(draft.client_language, (l) => LANGUAGE[l] ?? l)}
        />
      </Section>

      <Section title="Fees">
        <Row label="Fee kind" field={fee?.kind} text={shown(fee?.kind, (k) => FEE_KIND[k] ?? k)} />
        <Row
          label="Total agreed"
          field={fee?.total_paise}
          text={shown(fee?.total_paise, rupees)}
          optional
        />
        <Row
          label="Per appearance"
          field={fee?.appearance_fee_paise}
          text={shown(fee?.appearance_fee_paise, rupees)}
          optional
        />
        <Row
          label="Advance"
          field={draft.advance_paise}
          text={shown(draft.advance_paise, rupees)}
          optional
        />
        <Row
          label="Advance received?"
          field={draft.advance_status}
          text={shown(draft.advance_status, (s) => ADVANCE_STATUS[s] ?? s)}
          missingText="No advance mentioned"
          optional
        />
      </Section>

      {(draft.contacts ?? []).length > 0 && (
        <Section title="Others on the case">
          {(draft.contacts ?? []).map((c, i) => (
            <Row
              // biome-ignore lint/suspicious/noArrayIndexKey: drafts have no ids; read-only list.
              key={i}
              label={[c.role?.value, c.relation?.value, c.phone?.value].filter(Boolean).join(" · ")}
              field={c.name}
              text={shown(c.name)}
            />
          ))}
        </Section>
      )}
    </Frame>
  );
}

/** "Murugan paid 2,000 by UPI": the line the mic would add to that case's account. */
export function PaymentPreview({ draft, ...frame }: PreviewProps & { draft: PaymentDraft }) {
  const match = draft.case_match;
  const candidates = match?.candidates ?? [];
  const matched = candidates.find((c) => c.case_id === match?.case_id);
  const caseText =
    match?.status === "matched" && matched
      ? [matched.title, matched.case_number].filter(Boolean).join(" · ")
      : match?.status === "ambiguous"
        ? candidates.map((c) => c.title).join(" or ")
        : null;
  const caseField: Value<unknown> = {
    value: caseText,
    status:
      match?.status === "matched" ? "ok" : match?.status === "ambiguous" ? "ambiguous" : "missing",
    note: match?.status === "ambiguous" ? "More than one case fits" : null,
  };
  const empty = nothingRead([draft.client_name, draft.amount_paise, draft.method]) && !caseText;
  return (
    <Frame
      title="Payment"
      lead="What you received, against which case. Check every line."
      transcript={draft.transcript}
      empty={empty}
      {...frame}
    >
      {/* The one focal thing here: the amount, as big as it goes. */}
      <div className="mt-6 rounded-[28px] bg-surface p-6">
        <div className="flex items-start justify-between gap-3">
          <span
            className={
              draft.amount_paise?.value != null
                ? "text-[64px] leading-[0.9] font-display tracking-[-0.02em]"
                : "text-[34px] leading-[1.1] font-display text-ink-dim"
            }
          >
            {shown(draft.amount_paise, rupees) ?? "Amount not heard"}
          </span>
          <FieldStatusBadge status={draft.amount_paise?.status ?? "missing"} />
        </div>
        {draft.amount_paise?.note && (
          <p className="mt-2 text-[15px] font-medium text-ink-dim">{draft.amount_paise.note}</p>
        )}
      </div>
      <Section title="Details">
        <Row label="From" field={draft.client_name} text={shown(draft.client_name)} />
        <Row label="Case" field={caseField} text={caseText} />
        <Row
          label="Paid by"
          field={draft.method}
          text={shown(draft.method, (m) => METHOD[m] ?? m)}
        />
        <Row label="On" field={draft.occurred_on} text={shown(draft.occurred_on, longDate)} />
        <Row label="Note" field={draft.note} text={shown(draft.note)} optional />
      </Section>
    </Frame>
  );
}
