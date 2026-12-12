import { FolderInput, Mic, Plus } from "lucide-react";
import { type ReactNode, type Ref, useEffect, useMemo, useRef, useState } from "react";
import { Stamp } from "@/components/law/Stamp";
import { PrimaryButton, SecondaryButton } from "@/components/ui/PillButton";
import { Sheet } from "@/components/ui/Sheet";
import { longDate } from "@/features/confirm/draft";
import { FieldStatusBadge } from "@/features/confirm/FieldStatusBadge";
import { useAddCase } from "@/features/diary/diary";
import type { FieldStatus, PaymentDraft } from "@/lib/api/client";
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
  action,
  mainRef,
  children,
}: {
  title: string;
  transcript: string;
  empty: boolean;
  onEditWords: () => void;
  onClose: () => void;
  onSpeakAgain: () => void;
  /** The screen's own main action (File it): above Speak again, which steps back to outline. */
  action?: ReactNode;
  mainRef?: Ref<HTMLElement>;
  children: ReactNode;
}) {
  const speak = (
    <span className="flex items-center gap-2">
      <Mic aria-hidden="true" className="size-5" />
      Speak again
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
          <Stamp tilt={6} className="mt-2">
            Draft
          </Stamp>
        }
      />
      <HeardWords transcript={transcript} />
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
 * and the case number are there; then it lights up in ember with a little pop.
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
  ...frame
}: PreviewProps & {
  draft: IntakeDraft;
  /** Saved: go to the Cases page, where the thrown file lands. */
  onFiled: (caseId: string) => void;
}) {
  const [edits, setEdits] = useState<Edits>({});
  const [editing, setEditing] = useState<EditTarget | null>(null);
  const draft = useMemo(() => withEdits(heard, edits), [heard, edits]);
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
      <IntakeSummary draft={draft} onEdit={setEditing} />
      <FiledBundle file={newCase} />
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
              setEdits((was) => ({ ...was, ...e }));
              setEditing(null);
            }}
          />
        )}
      </Sheet>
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
    <Frame title="Payment" transcript={draft.transcript} empty={empty} {...frame}>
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
