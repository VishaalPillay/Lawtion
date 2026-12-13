import { CircleCheck, FolderInput, Mic, Plus } from "lucide-react";
import { type ReactNode, type Ref, useEffect, useMemo, useRef, useState } from "react";
import { Stamp } from "@/components/law/Stamp";
import { PrimaryButton, SecondaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import { Sheet } from "@/components/ui/Sheet";
import { longDate } from "@/features/confirm/draft";
import { FieldStatusBadge } from "@/features/confirm/FieldStatusBadge";
import { type DiaryCase, useAddCase, useDiary, useUpdateCase } from "@/features/diary/diary";
import {
  METHODS,
  newActionId,
  type PaymentMethod,
  paiseFromText,
  useRecordPayment,
  useSetFee,
} from "@/features/money/money";
import type { CaseEditDraft, CaseEditField, FieldStatus, PaymentDraft } from "@/lib/api/client";
import { gsap, reducedMotion } from "@/lib/gsap";
import { cn } from "@/lib/utils";
import { FiledBundle } from "./FiledBundle";
import { fileIt } from "./fileIt";
import { editTitle, IntakeEditor } from "./IntakeEditor";
import { IntakeSummary } from "./IntakeSummary";
import {
  type Edits,
  type EditTarget,
  fileBlocker,
  type IntakeDraft,
  toNewCase,
  withEdits,
} from "./intakeEdits";
import { rupees } from "./intent";
import { HeardWords, ResultHeader } from "./ResultHeader";

/** One extracted value as the card shows it. Mirrors the server's `Extracted[T]`. */
interface Value<T> {
  value?: T | null;
  status?: FieldStatus;
  note?: string | null;
}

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

/** Nothing could be read: say so plainly instead of a wall of red tags with no reason. */
function nothingRead(fields: (Value<unknown> | undefined)[]) {
  return fields.every((f) => f?.value == null);
}

function Frame({
  title,
  transcript,
  empty,
  onEditWords,
  onClose,
  onSpeakAgain,
  speakLabel = "Speak again",
  action,
  mainRef,
  plain = false,
  children,
}: {
  title: string;
  transcript: string;
  empty: boolean;
  onEditWords: () => void;
  onClose: () => void;
  onSpeakAgain: () => void;
  /** The speak button's words: "Add by voice" where speaking adds to this card. */
  speakLabel?: string;
  /** The screen's own main action (File it): above Speak again, which steps back to outline. */
  action?: ReactNode;
  mainRef?: Ref<HTMLElement>;
  /** A quieter top: no draft stamp, the words kept to two lines until tapped. */
  plain?: boolean;
  children: ReactNode;
}) {
  const speak = (
    <span className="flex items-center gap-2">
      <Mic aria-hidden="true" className="size-5" />
      {speakLabel}
    </span>
  );
  return (
    <main
      ref={mainRef}
      className="mx-auto flex min-h-svh max-w-md flex-col px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+24px)]"
    >
      <ResultHeader
        title={title}
        onEditWords={onEditWords}
        onClose={onClose}
        aside={
          plain ? undefined : (
            <Stamp tilt={6} className="mt-2">
              Draft
            </Stamp>
          )
        }
      />
      <HeardWords transcript={transcript} brief={plain} />
      {empty && (
        <p className="mt-6 text-[17px] leading-[1.45]">
          Couldn't read the details from these words yet.
        </p>
      )}
      {children}
      <div className="mt-auto pt-8">
        {action ? (
          <div className="flex flex-col gap-3">
            {action}
            <SecondaryButton onClick={onSpeakAgain}>{speak}</SecondaryButton>
          </div>
        ) : (
          <PrimaryButton onClick={onSpeakAgain}>{speak}</PrimaryButton>
        )}
      </div>
    </main>
  );
}

interface PreviewProps {
  onEditWords: () => void;
  onClose: () => void;
  onSpeakAgain: () => void;
}

/**
 * File it: off and dashed, naming what's missing (a tap opens that sheet), until both parties
 * are there; then it lights up in ember with a little pop.
 */
function FileButton({
  blocker,
  filing,
  onClick,
}: {
  blocker: { text: string } | null;
  filing: boolean;
  onClick: () => void;
}) {
  const button = useRef<HTMLButtonElement>(null);
  const ready = blocker === null;
  const wasReady = useRef(ready);
  useEffect(() => {
    if (ready && !wasReady.current && button.current && !reducedMotion()) {
      gsap.fromTo(button.current, { scale: 0.9 }, { scale: 1, duration: 0.6, ease: "spring" });
    }
    wasReady.current = ready;
  }, [ready]);
  return (
    <button
      ref={button}
      type="button"
      onClick={onClick}
      disabled={filing}
      className={cn(
        "flex w-full items-center justify-center gap-2.5 rounded-full px-6 transition-[transform,background-color,color] duration-300 ease-spring active:scale-96",
        ready
          ? "h-16 bg-ember text-[19px] font-semibold text-on-ember"
          : "h-14 border-[1.5px] border-dashed border-line text-[16px] font-medium text-ink-dim",
      )}
    >
      {ready ? (
        <>
          <FolderInput aria-hidden="true" className="size-6" />
          {filing ? "Filing…" : "File it"}
        </>
      ) : (
        <>
          <Plus aria-hidden="true" className="size-5 text-ember" />
          {blocker.text}
        </>
      )}
    </button>
  );
}

/**
 * "New case, Murugan against Selvam…": the case file the mic would open. Every party and line
 * opens a sheet to fix it; the lawyer's values sit on top of what was heard, so a later AI
 * read of the words does not undo them.
 */
export function IntakePreview({
  draft: heard,
  onFiled,
  edits: kept = {},
  onAddByVoice,
  ...frame
}: Omit<PreviewProps, "onSpeakAgain"> & {
  draft: IntakeDraft;
  /** Saved: go to the Cases page, where the thrown file lands. */
  onFiled: (caseId: string) => void;
  /** The lawyer's own changes from before a spoken addition: they stay on top. */
  edits?: Edits;
  /** "Add by voice": the mic again, for what's missing; the card and its edits come back. */
  onAddByVoice: (edits: Edits) => void;
}) {
  const [edits, setEdits] = useState<Edits>(kept);
  const [editing, setEditing] = useState<EditTarget | null>(null);
  const draft = useMemo(() => withEdits(heard, edits), [heard, edits]);
  const change = (e: Edits) => setEdits((was) => ({ ...was, ...e }));
  const add = useAddCase();
  const page = useRef<HTMLElement>(null);
  const [filing, setFiling] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const blocker = fileBlocker(draft);
  const newCase = toNewCase(draft);

  // Only the lawyer's tap files it: nothing here saves on its own.
  const file = () => {
    if (blocker) return setEditing(blocker.target);
    if (filing || !page.current) return;
    setFiling(true);
    setProblem(null);
    fileIt({
      page: page.current,
      saved: add.mutateAsync(newCase).then((c) => c.id),
      go: onFiled,
      fail: (e) => {
        setFiling(false);
        setProblem(e instanceof Error ? e.message : "Could not file the case.");
      },
    });
  };
  const fee = heard.fee;
  const empty = nothingRead([
    heard.petitioner,
    heard.respondent,
    heard.client_name,
    heard.client_phone,
    heard.case_type,
    heard.case_number,
    heard.next_date,
    fee?.total_paise,
    fee?.appearance_fee_paise,
    heard.advance_paise,
    heard.advance_status,
  ]);
  return (
    <Frame
      title="New case"
      transcript={draft.transcript}
      empty={empty}
      mainRef={page}
      plain
      speakLabel="Add by voice"
      onSpeakAgain={() => onAddByVoice(edits)}
      action={
        <>
          {problem && (
            <p
              role="alert"
              className="text-center text-[15px] leading-[1.45] font-medium text-danger"
            >
              {problem} Nothing was saved.
            </p>
          )}
          <FileButton blocker={blocker} filing={filing} onClick={file} />
        </>
      }
      {...frame}
    >
      <IntakeSummary draft={draft} onEdit={setEditing} onChange={change} />
      <FiledBundle file={newCase} />
      <Sheet
        open={editing !== null}
        title={editing ? editTitle(editing, draft) : ""}
        onClose={() => setEditing(null)}
      >
        {editing && (
          <IntakeEditor
            key={editing}
            target={editing}
            draft={draft}
            onSave={(e) => {
              change(e);
              setEditing(null);
            }}
          />
        )}
      </Sheet>
    </Frame>
  );
}

/**
 * "Murugan paid 2,000 by UPI": the line the mic adds to that case's account once the lawyer
 * taps Record. A payment belongs to one case: when the words fit more than one (or none),
 * the lawyer picks it. The amount and how it was paid are never guessed: if not heard, the
 * lawyer types or picks them before Record lights up.
 */
export function PaymentPreview({ draft, ...frame }: PreviewProps & { draft: PaymentDraft }) {
  const match = draft.case_match;
  const candidates = match?.candidates ?? [];
  const diaryCases = useDiary().data?.cases ?? [];
  const [caseId, setCaseId] = useState<string | null>(
    match?.status === "matched" ? (match.case_id ?? null) : null,
  );
  const heardAmount = draft.amount_paise?.value ?? null;
  const [amountText, setAmountText] = useState("");
  const [method, setMethod] = useState<PaymentMethod | null>(draft.method?.value ?? null);
  const [actionId] = useState(newActionId);
  const [hearingId, setHearingId] = useState<string | null>(null);
  const record = useRecordPayment();
  const amount = heardAmount ?? paiseFromText(amountText);
  // A payment counts against a hearing's fee only when the lawyer says which: never guessed.
  const unpaid =
    diaryCases.find((c) => c.id === caseId)?.history.filter((h) => h.fee && !h.fee.paid) ?? [];
  const choices =
    match?.status === "matched"
      ? []
      : candidates.length > 0
        ? candidates.map((c) => ({ id: c.case_id, title: c.title, number: c.case_number ?? "" }))
        : diaryCases.map((c) => ({ id: c.id, title: c.title, number: c.caseNumber }));
  const matched = candidates.find((c) => c.case_id === match?.case_id);
  const caseText =
    match?.status === "matched" && matched
      ? [matched.title, matched.case_number].filter(Boolean).join(" · ")
      : null;
  const caseField: Value<unknown> = {
    value: caseText,
    status:
      match?.status === "matched" ? "ok" : match?.status === "ambiguous" ? "ambiguous" : "missing",
    note: match?.status === "ambiguous" ? "More than one case fits" : null,
  };
  const empty = nothingRead([draft.client_name, draft.amount_paise, draft.method]) && !caseText;
  const blocker = !caseId
    ? "Pick the case to record it"
    : amount === null
      ? "Add the amount to record it"
      : method === null
        ? "Pick how it was paid"
        : null;

  // Only the lawyer's tap records it.
  const save = () => {
    if (blocker || !caseId || amount === null || method === null) return;
    record.mutate({
      case_id: caseId,
      amount_paise: amount,
      method,
      occurred_on: draft.occurred_on?.value ?? null,
      note: draft.note?.value ?? null,
      hearing_entry_id: hearingId,
      action_id: actionId,
    });
  };

  const action = record.data ? (
    <>
      <p
        className="flex items-center justify-center gap-2 text-[17px] font-medium text-positive"
        aria-live="polite"
      >
        <CircleCheck aria-hidden="true" className="size-5" />
        Recorded · receipt No. {record.data.receipt_no}
      </p>
      <PrimaryButton onClick={frame.onClose}>Done</PrimaryButton>
    </>
  ) : (
    <>
      {record.isError && (
        <p role="alert" className="text-center text-[15px] leading-[1.45] font-medium text-danger">
          {record.error.message}. Nothing was saved.
        </p>
      )}
      <PrimaryButton onClick={save} disabled={blocker !== null || record.isPending}>
        {record.isPending
          ? "Recording…"
          : (blocker ?? `Record ${amount !== null ? rupees(amount) : "it"}`)}
      </PrimaryButton>
    </>
  );

  return (
    <Frame title="Payment" transcript={draft.transcript} empty={empty} action={action} {...frame}>
      {/* The one focal thing here: the amount, as big as it goes. */}
      <div className="mt-6 rounded-[28px] bg-surface p-6">
        {heardAmount !== null ? (
          <>
            <div className="flex items-start justify-between gap-3">
              <span className="text-[64px] leading-[0.9] font-display tracking-[-0.02em]">
                {rupees(heardAmount)}
              </span>
              <FieldStatusBadge status={draft.amount_paise?.status ?? "missing"} />
            </div>
            {draft.amount_paise?.note && (
              <p className="mt-2 text-[15px] font-medium text-ink-dim">{draft.amount_paise.note}</p>
            )}
          </>
        ) : (
          <label className="flex flex-col gap-2">
            <span className="text-[15px] font-medium text-ink-dim">Amount not heard: type it</span>
            <span className="flex items-baseline gap-1">
              <span className="text-[40px] leading-none font-display text-ink-dim">₹</span>
              <input
                inputMode="numeric"
                value={amountText}
                onChange={(e) => setAmountText(e.target.value.replace(/[^\d,]/g, "").slice(0, 10))}
                placeholder="2,000"
                aria-label="Amount in rupees"
                className="w-full min-w-0 bg-transparent text-[56px] leading-none font-display outline-none placeholder:text-ink-dim/40"
              />
            </span>
          </label>
        )}
      </div>
      <Section title="Details">
        <Row label="From" field={draft.client_name} text={shown(draft.client_name)} />
        {caseText ? (
          <Row label="Case" field={caseField} text={caseText} />
        ) : (
          <li className="border-t border-line py-3">
            <p className="text-[15px] font-medium text-ink-dim">
              {match?.status === "ambiguous" ? "Which case is it for?" : "Which case?"}
            </p>
            <fieldset className="mt-2 flex flex-col gap-2">
              <legend className="sr-only">Case</legend>
              {choices.map((c) => (
                <label
                  key={c.id}
                  className={cn(
                    "flex min-h-14 cursor-pointer flex-col justify-center rounded-[20px] border px-4 py-2 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ink",
                    caseId === c.id ? "border-ember bg-ember/10" : "border-line",
                  )}
                >
                  <input
                    type="radio"
                    name="payment-case"
                    value={c.id}
                    checked={caseId === c.id}
                    onChange={() => {
                      setCaseId(c.id);
                      setHearingId(null);
                    }}
                    className="sr-only"
                  />
                  <span className="text-[17px] font-medium">{c.title}</span>
                  {c.number && (
                    <span className="text-[15px] font-medium text-ink-dim">{c.number}</span>
                  )}
                </label>
              ))}
            </fieldset>
          </li>
        )}
        <li className="border-t border-line py-3">
          <p className="mb-2 text-[15px] font-medium text-ink-dim">
            Paid by{draft.method?.value ? "" : " · not heard"}
          </p>
          <Segmented label="Paid by" options={METHODS} value={method} onChange={setMethod} />
        </li>
        {unpaid.length > 0 && (
          <li className="border-t border-line py-3">
            <p className="text-[15px] font-medium text-ink-dim">For a hearing still unpaid?</p>
            <fieldset className="mt-2 flex flex-col gap-2">
              <legend className="sr-only">For a hearing still unpaid?</legend>
              {[
                ...unpaid.map((h) => ({
                  id: h.id,
                  text: `${rupees(h.fee?.amountPaise ?? 0)} for ${longDate(h.date)}`,
                })),
                { id: "", text: "Not for one hearing" },
              ].map((o) => (
                <label
                  key={o.id || "none"}
                  className={cn(
                    "flex min-h-12 cursor-pointer items-center rounded-[20px] border px-4 py-2 text-[17px] font-medium has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ink",
                    (hearingId ?? "") === o.id ? "border-ember bg-ember/10" : "border-line",
                  )}
                >
                  <input
                    type="radio"
                    name="payment-hearing"
                    value={o.id}
                    checked={(hearingId ?? "") === o.id}
                    onChange={() => setHearingId(o.id || null)}
                    className="sr-only"
                  />
                  {o.text}
                </label>
              ))}
            </fieldset>
          </li>
        )}
        <Row label="On" field={draft.occurred_on} text={shown(draft.occurred_on, longDate)} />
        <Row label="Note" field={draft.note} text={shown(draft.note)} optional />
      </Section>
    </Frame>
  );
}

/** What each detail is called on the card, and where the diary keeps it now. */
const EDIT_FIELDS: { field: CaseEditField; label: string; now: (c: DiaryCase) => string }[] = [
  { field: "client_name", label: "Client's name", now: (c) => c.clientName },
  { field: "client_phone", label: "Client's phone", now: (c) => c.clientPhone },
  { field: "petitioner", label: "Petitioner", now: (c) => c.petitioner },
  { field: "respondent", label: "Respondent", now: (c) => c.respondent },
  { field: "opposite_party_phone", label: "Other side's phone", now: (c) => c.oppositePartyPhone },
  { field: "opposite_advocate", label: "Other side's advocate", now: (c) => c.oppositeAdvocate },
  {
    field: "opposite_advocate_phone",
    label: "Their advocate's phone",
    now: (c) => c.oppositeAdvocatePhone,
  },
  { field: "court_name", label: "Court", now: (c) => c.courtName },
  { field: "court_hall", label: "Hall", now: (c) => c.courtHall },
  { field: "case_number", label: "Case number", now: (c) => c.caseNumber },
  {
    field: "appearance_fee",
    label: "Fee per appearance",
    now: (c) => (c.fee?.eachPaise ? rupees(c.fee.eachPaise) : ""),
  },
  {
    field: "total_fee",
    label: "Fee for the whole case",
    now: (c) => (c.fee?.totalPaise ? rupees(c.fee.totalPaise) : ""),
  },
  {
    field: "advance",
    label: "Advance",
    now: (c) => (c.advancePaise ? rupees(c.advancePaise) : ""),
  },
];
const PHONES: CaseEditField[] = ["client_phone", "opposite_party_phone", "opposite_advocate_phone"];
const MONEY: CaseEditField[] = ["appearance_fee", "total_fee", "advance"];

/** A typed phone as the API keeps it: E.164. Ten digits are an Indian mobile. */
export function asE164(text: string): string | null {
  const digits = text.replace(/\D/g, "");
  if (digits.length === 10) return `+91${digits}`;
  if (digits.length === 12 && digits.startsWith("91")) return `+${digits}`;
  return null;
}

/**
 * "Change the other side's name in Murugan's case to Ravi" (D62): the case, what changes,
 * the diary's value now and the new one. Nothing changes until the lawyer taps; the server
 * keeps the old value in the case's history.
 */
export function CaseEditPreview({
  draft,
  tappedCaseId,
  ...frame
}: PreviewProps & {
  draft: CaseEditDraft;
  /** The case the mic was opened from: "case number is 456 of 2026" said on its page. */
  tappedCaseId?: string;
}) {
  const match = draft.case_match;
  const candidates = match?.candidates ?? [];
  const diaryCases = useDiary().data?.cases ?? [];
  // A case the words name wins; else the one whose page the mic was opened from.
  const [caseId, setCaseId] = useState<string | null>(
    match?.status === "matched" ? (match.case_id ?? null) : (tappedCaseId ?? null),
  );
  const [field, setField] = useState<CaseEditField | null>(draft.field?.value ?? null);
  const [text, setText] = useState(draft.new_value?.value ?? "");
  const update = useUpdateCase();
  const setFee = useSetFee();
  // A fee goes through the case's fee; every other detail, the advance included, is a patch.
  const saving = field === "appearance_fee" || field === "total_fee" ? setFee : update;
  const picked = diaryCases.find((c) => c.id === caseId);
  const choices =
    match?.status === "matched"
      ? []
      : candidates.length > 0
        ? candidates.map((c) => ({ id: c.case_id, title: c.title, number: c.case_number ?? "" }))
        : diaryCases.map((c) => ({ id: c.id, title: c.title, number: c.caseNumber }));
  if (picked && !choices.some((c) => c.id === picked.id) && match?.status !== "matched") {
    choices.unshift({ id: picked.id, title: picked.title, number: picked.caseNumber });
  }
  const matched = candidates.find((c) => c.case_id === match?.case_id);
  const about = EDIT_FIELDS.find((f) => f.field === field);
  const now = picked && about ? about.now(picked) : (draft.current_value ?? "");
  const phone = field !== null && PHONES.includes(field);
  const money = field !== null && MONEY.includes(field);
  const paise = money ? paiseFromText(text) : null;
  const value = phone ? asE164(text) : money ? (paise ? rupees(paise) : null) : text.trim();
  const blocker = !caseId
    ? "Pick the case"
    : field === null
      ? "Pick what to change"
      : !value
        ? phone
          ? "Type a 10-digit mobile number"
          : money
            ? "Type the amount"
            : "Add the new value"
        : value === now
          ? "That's already in the diary"
          : null;
  const empty = nothingRead([draft.field, draft.new_value]) && !matched;

  // Only the lawyer's tap changes the case.
  const save = () => {
    if (blocker || !caseId || field === null || !value) return;
    if (field === "appearance_fee" || field === "total_fee") {
      if (!paise) return;
      const fee = picked?.fee;
      // The other amount of the fee stays as it is; the kind follows what was changed.
      setFee.mutate({
        caseId,
        fee:
          field === "appearance_fee"
            ? { kind: "per_appearance", appearance_fee_paise: paise, total_paise: fee?.totalPaise }
            : {
                kind: fee?.kind === "per_stage" ? "per_stage" : "fixed",
                total_paise: paise,
                appearance_fee_paise: fee?.eachPaise,
              },
      });
    } else if (field === "advance") {
      if (paise) update.mutate({ caseId, patch: { advance_paise: paise } });
    } else {
      update.mutate({ caseId, patch: { [field]: value } });
    }
  };

  const action = saving.data ? (
    <>
      <p
        className="flex items-center justify-center gap-2 text-[17px] font-medium text-positive"
        aria-live="polite"
      >
        <CircleCheck aria-hidden="true" className="size-5" />
        Changed · the old value is kept in the case's history
      </p>
      <PrimaryButton onClick={frame.onClose}>Done</PrimaryButton>
    </>
  ) : (
    <>
      {saving.isError && (
        <p role="alert" className="text-center text-[15px] leading-[1.45] font-medium text-danger">
          {saving.error.message}. Nothing was changed.
        </p>
      )}
      <PrimaryButton onClick={save} disabled={blocker !== null || saving.isPending}>
        {saving.isPending ? "Changing…" : (blocker ?? "Change it")}
      </PrimaryButton>
    </>
  );

  return (
    <Frame
      title="Change a detail"
      transcript={draft.transcript}
      empty={empty}
      action={action}
      {...frame}
    >
      <div className="mt-6 rounded-[28px] bg-surface p-6">
        <p className="text-[15px] font-medium text-ink-dim">
          {about?.label ?? "What changes"}
          {draft.field?.note ? ` · ${draft.field.note}` : ""}
        </p>
        {now && (
          <p className="mt-3 text-[20px] leading-tight font-medium text-ink-dim line-through decoration-1">
            {now}
          </p>
        )}
        <label className="mt-2 flex flex-col gap-1">
          <span className="sr-only">New value</span>
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            inputMode={phone ? "tel" : money ? "numeric" : "text"}
            placeholder={phone ? "98400 12345" : money ? "₹2,000" : "Not heard: type it"}
            aria-label="New value"
            className="w-full min-w-0 bg-transparent text-[40px] leading-[1.05] font-display outline-none placeholder:text-ink-dim/40"
          />
        </label>
        {draft.said_old_value?.value &&
          now &&
          !now.toLowerCase().includes(draft.said_old_value.value.toLowerCase()) && (
            <p className="mt-2 text-[15px] font-medium text-ink-dim">
              You said it was “{draft.said_old_value.value}”: the diary has “{now}”.
            </p>
          )}
      </div>
      <Section title="Details">
        {matched && match?.status === "matched" ? (
          <Row
            label="Case"
            field={{ value: matched.title, status: "ok" }}
            text={[matched.title, matched.case_number].filter(Boolean).join(" · ")}
          />
        ) : (
          <li className="border-t border-line py-3">
            <p className="text-[15px] font-medium text-ink-dim">
              {match?.status === "ambiguous" ? "Which case is it?" : "Which case?"}
            </p>
            <fieldset className="mt-2 flex flex-col gap-2">
              <legend className="sr-only">Case</legend>
              {choices.map((c) => (
                <label
                  key={c.id}
                  className={cn(
                    "flex min-h-14 cursor-pointer flex-col justify-center rounded-[20px] border px-4 py-2 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ink",
                    caseId === c.id ? "border-ember bg-ember/10" : "border-line",
                  )}
                >
                  <input
                    type="radio"
                    name="edit-case"
                    value={c.id}
                    checked={caseId === c.id}
                    onChange={() => setCaseId(c.id)}
                    className="sr-only"
                  />
                  <span className="text-[17px] font-medium">{c.title}</span>
                  {c.number && (
                    <span className="text-[15px] font-medium text-ink-dim">{c.number}</span>
                  )}
                </label>
              ))}
            </fieldset>
          </li>
        )}
        {(draft.field?.value == null || draft.field.status !== "ok") && (
          <li className="border-t border-line py-3">
            <label className="flex flex-col gap-2">
              <span className="text-[15px] font-medium text-ink-dim">What changes</span>
              <select
                value={field ?? ""}
                onChange={(e) => setField((e.target.value || null) as CaseEditField | null)}
                className="min-h-14 rounded-[20px] border border-line bg-transparent px-4 text-[17px] font-medium"
              >
                <option value="">Pick one</option>
                {EDIT_FIELDS.map((f) => (
                  <option key={f.field} value={f.field}>
                    {f.label}
                  </option>
                ))}
              </select>
            </label>
          </li>
        )}
      </Section>
    </Frame>
  );
}
