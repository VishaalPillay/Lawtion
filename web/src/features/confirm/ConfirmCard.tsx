import { format, parseISO } from "date-fns";
import { ChevronLeft, ChevronRight, CircleAlert, Mic, PenLine, Plus, X } from "lucide-react";
import { type ReactNode, useEffect, useReducer, useState } from "react";
import { FrostedPill, PrimaryButton, SecondaryButton } from "@/components/ui/PillButton";
import { Sheet } from "@/components/ui/Sheet";
import type { HearingDraft, Schemas } from "@/lib/api/client";
import type { Engine } from "@/lib/audio/speech";
import { cn } from "@/lib/utils";
import {
  caseConflict,
  changedLabel,
  type FieldStatus,
  longDate,
  needsNextDate,
  OUTCOMES,
  OWNERS,
  PURPOSES,
  type ReviewDraft,
  reviewReducer,
  saveBlockers,
  selectedCase,
  type TaskOwner,
  toConfirmed,
  toHearingDraft,
  toReview,
} from "./draft";
import { CaseEditor, DateEditor, TaskEditor, TextEditor } from "./editors";
import { FieldStatusBadge } from "./FieldStatusBadge";
import { useVoiceFix, VoiceFixPanel } from "./VoiceFix";

export type ConfirmedHearing = ReturnType<typeof toConfirmed>;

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
  /**
   * Apply one spoken or typed fix (POST /api/drafts/correct). Without it there is no fix
   * button, and the card is edited by tapping only.
   */
  correct?: (draft: HearingDraft, utterance: string) => Promise<Schemas["CorrectionResult"]>;
  /** How the fix is heard: the same engine as capture; "none" means typing only. */
  engine?: Engine;
}

/** A diary line: value on top, what it is underneath, its state on the right. Tap to fix. */
function Row({
  title,
  meta,
  status,
  statusLabel,
  onClick,
  muted,
}: {
  title: ReactNode;
  meta: ReactNode;
  status?: FieldStatus;
  statusLabel?: string;
  onClick: () => void;
  muted?: boolean;
}) {
  return (
    <li className="border-t border-line">
      <button
        type="button"
        onClick={onClick}
        className="flex min-h-16 w-full items-center gap-3 py-3 text-left"
      >
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className={cn("text-lg font-medium", muted && "text-ink-dim")}>{title}</span>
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

function SectionTitle({ children, status }: { children: ReactNode; status?: FieldStatus }) {
  return (
    <div className="mb-2 flex items-center justify-between gap-3">
      <h2 className="text-[21px] leading-[1.2] font-display">{children}</h2>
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
  correct,
  engine = "none",
}: ConfirmCardProps) {
  const [d, dispatch] = useReducer(reviewReducer, draft, toReview);
  // Worked out once, from the draft as it arrived: the lawyer's pick settles it.
  const [heardCase] = useState(() => caseConflict(draft, tappedCaseId));
  const [editing, setEditing] = useState<Editing | null>(null);
  const [fixing, setFixing] = useState(false);
  const [fixText, setFixText] = useState("");
  const [fixProblem, setFixProblem] = useState<string | null>(null);
  const [working, setWorking] = useState(false);
  const [undo, setUndo] = useState<{ label: string; before: ReviewDraft } | null>(null);

  const applyFix = async (utterance: string) => {
    if (!correct || !utterance.trim()) return;
    setFixText(utterance);
    setFixProblem(null);
    setWorking(true);
    const before = d;
    try {
      const r = await correct(toHearingDraft(before), utterance.trim());
      const changed = r.changed ?? [];
      if (!r.understood || changed.length === 0) {
        setFixProblem(r.message ?? "Didn't catch a change. Try “change the date to 15 January”.");
        return;
      }
      dispatch({ type: "voice", result: r.draft, changed });
      setUndo({ label: changedLabel(changed), before });
      setFixing(false);
    } catch (e) {
      setFixProblem(e instanceof Error ? e.message : "Could not make the change.");
    } finally {
      setWorking(false);
    }
  };
  const voice = useVoiceFix(engine, (heard) => void applyFix(heard));

  useEffect(() => {
    if (!undo) return;
    const t = setTimeout(() => setUndo(null), 8000);
    return () => clearTimeout(t);
  }, [undo]);

  const openFix = () => {
    setFixProblem(null);
    setFixText("");
    setFixing(true);
    voice.start(); // inside the tap, for iOS
  };
  const closeFix = () => {
    voice.cancel();
    setFixing(false);
  };
  const close = () => setEditing(null);
  const blockers = saveBlockers(d);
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
    <div className="mx-auto max-w-md px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-52">
      <header className="flex items-center justify-between">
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
      </header>

      <h1 className="mt-6 text-[34px] leading-[1.1] font-display tracking-[-0.01em]">
        Check the entry
      </h1>
      <p className="mt-1 text-[15px] leading-[1.45] font-medium text-ink-dim">
        Tap anything to fix it. Nothing is saved until you confirm.
      </p>

      {d.flags.length > 0 && (
        <ul className="mt-5 flex flex-col gap-2 rounded-[28px] bg-caution/10 p-5 text-[15px] leading-[1.45] font-medium">
          {d.flags.map((flag) => (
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
        className="mt-6 w-full rounded-[28px] bg-surface p-6 text-left transition-transform duration-300 ease-spring active:scale-[0.98]"
      >
        {nextDate ? (
          <span className="flex items-end gap-4">
            <span className="text-[112px] leading-[0.82] font-display tracking-[-0.03em]">
              {format(nextDate, "d")}
            </span>
            <span className="flex flex-col pb-1 text-[21px] leading-[1.3]">
              <span>{format(nextDate, "EEEE")}</span>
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
        <SectionTitle status={d.outcome.status}>Outcome</SectionTitle>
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
          {undo && (
            <div
              aria-live="polite"
              className="flex items-center justify-between gap-2.5 rounded-full bg-ink py-1.5 pr-1.5 pl-[18px] text-on-accent"
            >
              <p className="min-w-0 truncate text-[15px] font-medium">
                <b className="font-bold">Changed</b> {undo.label}.
              </p>
              <button
                type="button"
                onClick={() => {
                  dispatch({ type: "restore", draft: undo.before });
                  setUndo(null);
                }}
                className="min-h-11 shrink-0 rounded-full bg-on-accent px-4 text-sm font-semibold text-ink"
              >
                Undo
              </button>
            </div>
          )}
          <div className="flex items-center gap-2.5">
            {correct && (
              <button
                type="button"
                onClick={openFix}
                aria-label={engine === "none" ? "Type a fix" : "Fix by voice"}
                className="flex size-13 shrink-0 items-center justify-center rounded-full bg-capsule text-on-capsule transition-transform duration-300 ease-spring active:scale-96"
              >
                {engine === "none" ? (
                  <PenLine aria-hidden="true" className="size-5" />
                ) : (
                  <Mic aria-hidden="true" className="size-5" />
                )}
              </button>
            )}
            <PrimaryButton
              disabled={blockers.length > 0 || saving}
              onClick={() => onConfirm(toConfirmed(d))}
              className="min-w-0 flex-1"
            >
              {saving ? "Saving…" : "Confirm and save"}
            </PrimaryButton>
          </div>
        </div>
      </div>

      <Sheet open={fixing} title="Say the fix" onClose={closeFix}>
        <VoiceFixPanel
          voice={voice}
          text={fixText}
          onText={setFixText}
          onApply={(t) => void applyFix(t)}
          working={working}
          problem={fixProblem}
        />
      </Sheet>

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
