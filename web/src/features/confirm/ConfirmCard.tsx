import { format, parseISO } from "date-fns";
import { ChevronLeft, ChevronRight, CircleAlert, Plus, X } from "lucide-react";
import { type ReactNode, useEffect, useReducer, useRef, useState } from "react";
import { Scribble } from "@/components/law/Scribble";
import { TopBar } from "@/components/layout/TopBar";
import { FrostedPill, PrimaryButton, SecondaryButton } from "@/components/ui/PillButton";
import { Sheet } from "@/components/ui/Sheet";
import { rupees } from "@/features/capture/intent";
import type { HearingDraft } from "@/lib/api/client";
import type { Engine } from "@/lib/audio/speech";
import { cn } from "@/lib/utils";
import {
  applyCorrection,
  CHANGED_LABELS,
  type CorrectionResult,
  caseConflict,
  type FieldStatus,
  longDate,
  needsNextDate,
  OUTCOMES,
  OWNERS,
  openFlags,
  PURPOSES,
  type ReviewDraft,
  reviewReducer,
  saveBlockers,
  selectedCase,
  type TaskOwner,
  toConfirmed,
  toDraft,
  toReview,
} from "./draft";
import { CaseEditor, DateEditor, TaskEditor, TextEditor } from "./editors";
import { FieldStatusBadge } from "./FieldStatusBadge";
import { type FixReply, VoiceFix } from "./VoiceFix";

/** The entry as confirmed, and whether the lawyer appeared (their fee is charged only then). */
export type ConfirmedHearing = ReturnType<typeof toConfirmed> & { appeared: boolean };

type Editing =
  | { kind: "case" }
  | { kind: "nextDate" }
  | { kind: "hearingDate" }
  | { kind: "purpose" }
  | { kind: "direction"; id: string | null }
  | { kind: "task"; id: string | null }
  | { kind: "discard" };

interface ConfirmCardProps {
  draft: HearingDraft;
  onConfirm: (entry: ConfirmedHearing) => void;
  onStartOver: () => void;
  onDiscard: () => void;
  /** True while POST /api/hearings is saving the confirmed entry. */
  saving?: boolean;
  /** Why the last save failed; the lawyer's edits stay on the card. */
  saveError?: string | null;
  /** The case the lawyer tapped on Today before recording, if any. */
  tappedCaseId?: string;
  /** How this phone can listen, for the correction mic. "none" means type the fix. */
  engine?: Engine;
  /** POST /api/drafts/correct. Without it the card has no correction mic. */
  onCorrect?: (draft: HearingDraft, utterance: string) => Promise<CorrectionResult>;
  /**
   * The AI check's draft, when it arrives after the card is shown (the speech socket's
   * `patch`). Applied once, marked like a spoken fix and undoable.
   */
  improved?: { draft: HearingDraft; changed: string[] } | null;
  /** The case's per-appearance fee in paise, if it has one: saving charges it. */
  appearanceFee?: (caseId: string) => number | null;
}

/** Highlighter swiped under a value the lawyer's spoken correction just changed. */
function Amended({ on, children }: { on: boolean; children: ReactNode }) {
  if (!on) return <>{children}</>;
  return (
    <span data-amended="" className="relative">
      <span
        aria-hidden="true"
        className="absolute inset-x-[-4px] bottom-0.5 h-[55%] -rotate-[0.6deg] -skew-x-12 rounded-[2px] bg-highlight/85"
      />
      <span className="relative">{children}</span>
      <span className="sr-only"> (just changed: check it)</span>
    </span>
  );
}

/** A diary line: value on top, what it is underneath, its state on the right. Tap to fix. */
function Row({
  title,
  meta,
  status,
  statusLabel,
  onClick,
  muted,
  amended = false,
}: {
  title: ReactNode;
  meta: ReactNode;
  status?: FieldStatus;
  statusLabel?: string;
  onClick: () => void;
  muted?: boolean;
  amended?: boolean;
}) {
  return (
    <li className="border-t border-line">
      <button
        type="button"
        onClick={onClick}
        className="flex min-h-16 w-full items-center gap-3 py-3 text-left"
      >
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className={cn("text-lg font-medium", muted && "text-ink-dim")}>
            <Amended on={amended}>{title}</Amended>
          </span>
          <span className="text-[15px] leading-[1.45] font-medium text-ink-dim">{meta}</span>
        </span>
        {status && <FieldStatusBadge status={status} label={statusLabel} />}
        <ChevronRight aria-hidden="true" className="size-5 shrink-0 text-ink-dim" />
      </button>
    </li>
  );
}

function AddRow({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <li className="border-t border-line">
      <button
        type="button"
        onClick={onClick}
        className="flex min-h-14 w-full items-center gap-2 text-[17px] font-medium"
      >
        <Plus aria-hidden="true" className="size-5" />
        {label}
      </button>
    </li>
  );
}

function SectionTitle({
  children,
  status,
  amended = false,
}: {
  children: ReactNode;
  status?: FieldStatus;
  amended?: boolean;
}) {
  return (
    <div className="mb-2 flex items-center justify-between gap-3">
      <h2
        data-amended={amended ? "" : undefined}
        className="flex items-baseline gap-3 text-[21px] leading-[1.2] font-display"
      >
        {children}
        {amended && <Scribble className="text-[20px]">amended</Scribble>}
      </h2>
      {status && <FieldStatusBadge status={status} />}
    </div>
  );
}

/**
 * The confirm card (Speak → Understand → **Confirm**). Shows every extracted field with its
 * honesty status; the lawyer fixes anything by tapping it. Nothing is saved until "Confirm and
 * save", which stays blocked while the case, outcome or next date is unsettled.
 */
export function ConfirmCard({
  draft,
  onConfirm,
  onStartOver,
  onDiscard,
  saving = false,
  saveError = null,
  tappedCaseId,
  engine = "none",
  onCorrect,
  improved = null,
  appearanceFee,
}: ConfirmCardProps) {
  const [d, dispatch] = useReducer(reviewReducer, draft, toReview);
  const [applying, setApplying] = useState<string | null>(null);
  const [reply, setReply] = useState<FixReply | null>(null);
  // The card just before and just after the last spoken fix. Undo is offered only while the
  // card is still exactly "after": once the lawyer edits anything, undoing would lose it.
  const [undo, setUndo] = useState<{ before: ReviewDraft; after: ReviewDraft } | null>(null);
  const latest = useRef(d);
  latest.current = d;
  const amended = (key: string) => d.amended.includes(key);

  // The correction slip can cover the field a fix changed: bring the first mark into view.
  useEffect(() => {
    if (d.amended.length === 0) return;
    document.querySelector("[data-amended]")?.scrollIntoView?.({ block: "center" });
  }, [d.amended]);

  /** Send the card as the lawyer sees it now, then apply only what the server changed. */
  const correct = async (utterance: string) => {
    if (!onCorrect) return;
    const sent = toDraft(d);
    setApplying(utterance);
    setReply(null);
    setUndo(null);
    try {
      const result = await onCorrect(sent, utterance);
      const what = (result.understood === false ? [] : (result.changed ?? []))
        .map((c) => CHANGED_LABELS[c])
        .filter((c): c is string => c !== undefined);
      if (what.length === 0) {
        setReply({
          kind: "unclear",
          message:
            result.message ?? "Didn't catch which field to change. Tap the field to edit it.",
        });
      } else {
        // Applied to the card as it is now: a tap edit made while the fix was out is kept.
        const before = latest.current;
        const after = applyCorrection(before, sent, result);
        dispatch({ type: "restore", draft: after });
        setUndo({ before, after });
        setReply({ kind: "amended", what });
      }
    } catch (e) {
      setReply({
        kind: "failed",
        message: e instanceof Error ? `${e.message}.` : "Could not make the change.",
      });
    } finally {
      setApplying(null);
    }
  };
  // The AI check came back after the card was shown. Apply what it changed to the card as it
  // is now, marked and undoable. A field the lawyer already set by hand stays theirs, and the
  // change isn't logged as one of their corrections: it is still what the mic understood.
  const [arrived] = useState(draft);
  // biome-ignore lint/correctness/useExhaustiveDependencies: once per AI check, on arrival.
  useEffect(() => {
    if (!improved) return;
    const before = latest.current;
    const mine = new Set(before.corrections.map((c) => c.field));
    const changed = improved.changed.filter((f) => f in CHANGED_LABELS && !mine.has(f));
    if (changed.length === 0) return;
    const after = {
      ...applyCorrection(before, arrived, { draft: improved.draft, changed, understood: true }),
      corrections: before.corrections,
    };
    dispatch({ type: "restore", draft: after });
    setUndo({ before, after });
    setReply({
      kind: "amended",
      what: changed.flatMap((c) => CHANGED_LABELS[c] ?? []),
      by: "check",
    });
  }, [improved]);

  // Worked out once, from the draft as it arrived: the lawyer's pick settles it.
  const [heardCase] = useState(() => caseConflict(draft, tappedCaseId));
  const [editing, setEditing] = useState<Editing | null>(null);
  const close = () => setEditing(null);
  const blockers = saveBlockers(d);
  const flags = openFlags(d);
  const chosenCase = selectedCase(d);
  const nd = d.nextDate;
  const nextDate = nd.value ? parseISO(nd.value) : null;
  const yearAssumed =
    nd.status === "inferred" && (nd.note?.toLowerCase().includes("year") ?? false);
  const dateNeeded = needsNextDate(d.outcome.value);
  const editingDirection =
    editing?.kind === "direction" ? d.directions.find((x) => x.id === editing.id) : undefined;
  const editingTask =
    editing?.kind === "task" ? d.tasks.find((t) => t.id === editing.id) : undefined;
  const taskGroups = [
    ...OWNERS.map((o) => ({
      key: o.value,
      label: o.label,
      tasks: d.tasks.filter((t) => t.owner.value === o.value),
    })),
    { key: "unknown", label: "Owner unclear", tasks: d.tasks.filter((t) => !t.owner.value) },
  ].filter((g) => g.tasks.length > 0);

  // Saving charges the case's appearance fee, unless the lawyer says they didn't appear.
  const [appeared, setAppeared] = useState(true);
  const fee = d.caseMatch.caseId ? (appearanceFee?.(d.caseMatch.caseId) ?? null) : null;

  // Never saves mid-correction: the lawyer confirms what the card shows once it settles.
  const confirmButton = (
    <PrimaryButton
      disabled={blockers.length > 0 || saving || applying !== null}
      onClick={() => onConfirm({ ...toConfirmed(d), appeared })}
    >
      {saving ? "Saving…" : "Confirm and save"}
    </PrimaryButton>
  );

  const sheetTitle: Record<Editing["kind"], string> = {
    case: "Which case?",
    nextDate: "Next date",
    hearingDate: "Hearing date",
    purpose: "Purpose of the next hearing",
    direction: editingDirection ? "Court direction" : "Add a direction",
    task: editingTask ? "Task" : "Add a task",
    discard: "Discard this update?",
  };

  return (
    <div
      className={cn(
        "mx-auto max-w-md px-6 pt-[calc(env(safe-area-inset-top)+20px)]",
        // Room under the last row for the fixed bar, which grows with the correction slip.
        onCorrect ? "pb-80" : "pb-52",
      )}
    >
      <TopBar>
        <FrostedPill onClick={onStartOver} className="border-line pl-3">
          <ChevronLeft aria-hidden="true" className="size-[18px]" />
          Edit words
        </FrostedPill>
        <FrostedPill
          onClick={() => setEditing({ kind: "discard" })}
          aria-label="Discard"
          className="w-11 justify-center border-line px-0"
        >
          <X aria-hidden="true" className="size-5" />
        </FrostedPill>
      </TopBar>

      <h1 className="mt-3 text-[34px] leading-[1.1] font-display tracking-[-0.01em]">
        Check the entry
      </h1>

      {flags.length > 0 && (
        <ul className="mt-5 flex flex-col gap-2 rounded-[28px] bg-caution/10 p-5 text-[15px] leading-[1.45] font-medium">
          {flags.map((flag) => (
            <li key={flag} className="flex gap-2">
              <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-caution" />
              {flag}
            </li>
          ))}
        </ul>
      )}

      {/* The one focal thing on this screen: the next date, in full, as big as it goes. */}
      <button
        type="button"
        onClick={() => setEditing({ kind: "nextDate" })}
        className="relative mt-6 w-full rounded-[28px] bg-surface p-6 text-left transition-transform duration-300 ease-spring active:scale-[0.98]"
      >
        {amended("nextDate") && (
          <Scribble tilt={8} className="absolute top-5 right-6">
            amended
          </Scribble>
        )}
        {nextDate ? (
          <span className="flex items-end gap-4">
            <span className="text-[112px] leading-[0.82] font-display tracking-[-0.03em]">
              {format(nextDate, "d")}
            </span>
            <span className="flex flex-col pb-1 text-[21px] leading-[1.3]">
              <span>
                <Amended on={amended("nextDate")}>{format(nextDate, "EEEE")}</Amended>
              </span>
              <span>
                {format(nextDate, "MMMM")}{" "}
                <span className={cn(yearAssumed && "rounded-md bg-caution/10 px-1 text-caution")}>
                  {format(nextDate, "yyyy")}
                </span>
              </span>
            </span>
          </span>
        ) : (
          <span className="block text-[34px] leading-[1.1] font-display tracking-[-0.01em]">
            {dateNeeded ? "No next date yet" : "No next date needed"}
          </span>
        )}
        <span className="mt-4 flex flex-wrap items-center gap-2">
          {dateNeeded && (
            <FieldStatusBadge status={nd.status} label={yearAssumed ? "Year assumed" : undefined} />
          )}
          <span className="text-[15px] font-medium text-ink-dim">
            {dateNeeded ? "Next hearing · tap to change" : "The case is disposed or reserved"}
          </span>
        </span>
        {nd.evidence && (
          <span className="mt-2 block text-[15px] text-ink-dim">You said “{nd.evidence}”</span>
        )}
        {nd.note && dateNeeded && (
          <span className="mt-1 block text-[15px] text-ink-dim">{nd.note}</span>
        )}
      </button>

      <section className="mt-8">
        <SectionTitle status={d.outcome.status} amended={amended("outcome")}>
          Outcome
        </SectionTitle>
        <div role="radiogroup" aria-label="Outcome" className="grid grid-cols-2 gap-2">
          {OUTCOMES.map((o) => {
            const on = d.outcome.value === o.value;
            return (
              // biome-ignore lint/a11y/useSemanticElements: chip-style radio, 52px tap target.
              <button
                key={o.value}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => dispatch({ type: "outcome", value: o.value })}
                className={cn(
                  "min-h-13 rounded-full border px-4 text-[17px] font-medium transition-colors duration-300",
                  on ? "border-accent bg-accent text-on-accent" : "border-line bg-pill text-ink",
                )}
              >
                {o.label}
              </button>
            );
          })}
        </div>
      </section>

      <section className="mt-8">
        <SectionTitle>The entry</SectionTitle>
        <ul className="border-b border-line">
          <Row
            title={
              chosenCase ? chosenCase.title : d.caseMatch.caseId ? "Case chosen" : "Which case?"
            }
            meta={
              chosenCase?.case_number ??
              (heardCase
                ? "You tapped one case, but the update names another"
                : d.caseMatch.status === "ambiguous"
                  ? "A few cases match"
                  : "Case")
            }
            status={
              d.caseMatch.caseId
                ? undefined
                : d.caseMatch.status === "ambiguous"
                  ? "ambiguous"
                  : "missing"
            }
            muted={!d.caseMatch.caseId}
            onClick={() => setEditing({ kind: "case" })}
          />
          <Row
            title={longDate(d.hearingDate)}
            meta="Hearing date"
            onClick={() => setEditing({ kind: "hearingDate" })}
          />
          <Row
            title={d.purpose.value ?? "Add the purpose"}
            meta="Purpose of the next hearing"
            status={d.purpose.status}
            muted={!d.purpose.value}
            amended={amended("purpose")}
            onClick={() => setEditing({ kind: "purpose" })}
          />
        </ul>
      </section>

      <section className="mt-8">
        <SectionTitle>Court directions</SectionTitle>
        <ul className="border-b border-line">
          {d.directions.map((x) => (
            <Row
              key={x.id}
              title={x.value ?? "Unclear direction"}
              meta={x.evidence ? `You said “${x.evidence}”` : "Set by you"}
              status={x.status}
              amended={amended(`direction:${x.id}`)}
              onClick={() => setEditing({ kind: "direction", id: x.id })}
            />
          ))}
          <AddRow
            label="Add a direction"
            onClick={() => setEditing({ kind: "direction", id: null })}
          />
        </ul>
      </section>

      <section className="mt-8">
        <SectionTitle>Tasks</SectionTitle>
        {taskGroups.map((g) => (
          <div key={g.key}>
            <h3 className="mt-3 mb-1 text-[15px] font-medium text-ink-dim">{g.label}</h3>
            <ul>
              {g.tasks.map((t) => (
                <Row
                  key={t.id}
                  title={t.description}
                  meta={t.evidence ? `You said “${t.evidence}”` : "Set by you"}
                  status={t.owner.status}
                  statusLabel={t.owner.value ? undefined : "Who?"}
                  amended={amended(`task:${t.id}`)}
                  onClick={() => setEditing({ kind: "task", id: t.id })}
                />
              ))}
            </ul>
          </div>
        ))}
        <ul className="mt-1 border-b border-line">
          <AddRow label="Add a task" onClick={() => setEditing({ kind: "task", id: null })} />
        </ul>
      </section>

      {fee !== null && (
        <section className="mt-8">
          <SectionTitle>Fee</SectionTitle>
          <div className="flex min-h-16 items-center justify-between gap-4 border-y border-line py-3">
            <span className="flex min-w-0 flex-col gap-0.5">
              <span id="appeared-label" className="text-lg font-medium">
                {appeared ? `${rupees(fee)} added to the bill` : "Nothing charged"}
              </span>
              <span className="text-[15px] leading-[1.45] font-medium text-ink-dim">
                {appeared ? "You appeared" : "You didn't appear"}
              </span>
            </span>
            <button
              type="button"
              role="switch"
              aria-checked={appeared}
              aria-labelledby="appeared-label"
              onClick={() => setAppeared((v) => !v)}
              className={cn(
                "relative h-8 w-14 shrink-0 rounded-full transition-colors",
                appeared ? "bg-ember" : "bg-line",
              )}
            >
              <span
                aria-hidden="true"
                className={cn(
                  "absolute top-1 size-6 rounded-full bg-ground transition-[left]",
                  appeared ? "left-7" : "left-1",
                )}
              />
            </button>
          </div>
        </section>
      )}

      <details className="mt-8 rounded-[28px] bg-surface px-6 py-4">
        <summary className="flex min-h-11 cursor-pointer items-center text-[17px] font-medium">
          What you said
        </summary>
        <p className="mt-2 text-[17px] leading-[1.5]">{d.transcript}</p>
        <p className="mt-3 text-[15px] font-medium text-ink-dim">
          Read by{" "}
          {d.source === "rules" ? "LAWTION's court-phrase rules" : "rules and AI, cross-checked"}.
        </p>
      </details>

      {/* Primary action in the bottom third, always reachable with a thumb. */}
      <div className="fixed inset-x-0 bottom-0 z-10 bg-ground/95 px-6 pt-3 pb-[calc(env(safe-area-inset-bottom)+20px)] backdrop-blur-[18px]">
        <div className="mx-auto flex max-w-md flex-col gap-2.5">
          {blockers.length > 0 && (
            <p
              className="flex items-start gap-2 text-[15px] leading-[1.45] font-medium"
              aria-live="polite"
            >
              <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-danger" />
              {blockers[0]}
              {blockers.length > 1 && (
                <span className="text-ink-dim"> (+{blockers.length - 1} more)</span>
              )}
            </p>
          )}
          {saveError && blockers.length === 0 && (
            <p
              role="alert"
              className="flex items-start gap-2 text-[15px] leading-[1.45] font-medium text-danger"
            >
              <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              {saveError} Nothing was saved; your edits are still here.
            </p>
          )}
          {onCorrect ? (
            <VoiceFix
              engine={engine}
              applying={applying}
              // "Marked in yellow" is only true until the next tap edit takes the marks off.
              reply={reply?.kind === "amended" && undo?.after !== d ? null : reply}
              onSaid={(utterance) => void correct(utterance)}
              onStart={() => {
                setReply(null);
                setUndo(null);
              }}
              onUndo={
                undo && undo.after === d
                  ? () => {
                      dispatch({ type: "restore", draft: undo.before });
                      setUndo(null);
                      setReply({ kind: "undone" });
                    }
                  : undefined
              }
            >
              {confirmButton}
            </VoiceFix>
          ) : (
            confirmButton
          )}
        </div>
      </div>

      <Sheet
        open={editing !== null}
        title={editing ? sheetTitle[editing.kind] : ""}
        onClose={close}
      >
        {editing?.kind === "case" && (
          <CaseEditor
            candidates={d.caseMatch.candidates}
            selected={d.caseMatch.caseId}
            tappedId={tappedCaseId}
            heardId={heardCase?.case_id}
            onPick={(caseId) => {
              dispatch({ type: "case", caseId });
              close();
            }}
          />
        )}
        {editing?.kind === "nextDate" && (
          <DateEditor
            initial={nd.value}
            label="Date of the next hearing"
            onSave={(value) => {
              dispatch({ type: "nextDate", value });
              close();
            }}
          />
        )}
        {editing?.kind === "hearingDate" && (
          <DateEditor
            initial={d.hearingDate}
            label="Date of today's hearing"
            onSave={(value) => {
              dispatch({ type: "hearingDate", value });
              close();
            }}
          />
        )}
        {editing?.kind === "purpose" && (
          <TextEditor
            initial={d.purpose.value}
            label="What the next hearing is for"
            placeholder="Evidence"
            suggestions={PURPOSES}
            saveLabel="Use this purpose"
            onSave={(value) => {
              dispatch({ type: "purpose", value });
              close();
            }}
          />
        )}
        {editing?.kind === "direction" && (
          <TextEditor
            initial={editingDirection?.value ?? null}
            label="What the court directed"
            placeholder="Respondent to file the rent ledger"
            saveLabel={editingDirection ? "Save direction" : "Add direction"}
            onSave={(value) => {
              if (editingDirection) dispatch({ type: "direction", id: editingDirection.id, value });
              else dispatch({ type: "addDirection", value });
              close();
            }}
            onDelete={
              editingDirection
                ? () => {
                    dispatch({ type: "removeDirection", id: editingDirection.id });
                    close();
                  }
                : undefined
            }
          />
        )}
        {editing?.kind === "task" && (
          <TaskEditor
            initialDescription={editingTask?.description ?? ""}
            initialOwner={editingTask?.owner.value ?? null}
            onSave={(description: string, owner: TaskOwner) => {
              if (editingTask) dispatch({ type: "task", id: editingTask.id, description, owner });
              else dispatch({ type: "addTask", description, owner });
              close();
            }}
            onDelete={
              editingTask
                ? () => {
                    dispatch({ type: "removeTask", id: editingTask.id });
                    close();
                  }
                : undefined
            }
          />
        )}
        {editing?.kind === "discard" && (
          <div className="flex flex-col gap-3">
            <p className="mb-2 text-[17px] leading-[1.45] text-ink-dim">
              Nothing from this update has been saved. Discarding drops it for good.
            </p>
            <SecondaryButton onClick={onDiscard} className="border-danger text-danger">
              Discard update
            </SecondaryButton>
            <PrimaryButton onClick={close}>Keep checking</PrimaryButton>
          </div>
        )}
      </Sheet>
    </div>
  );
}
