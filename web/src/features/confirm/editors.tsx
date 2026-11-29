import { isValid, parseISO } from "date-fns";
import { Check } from "lucide-react";
import { useId, useState } from "react";
import { PrimaryButton, SecondaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import { cn } from "@/lib/utils";
import { type CaseCandidate, longDate, OWNERS, type TaskOwner } from "./draft";

const inputClass =
  "w-full rounded-[12px] border border-line bg-ground px-4 py-3 text-[17px] text-ink outline-none focus:border-ink";

function Actions({
  saveLabel,
  canSave,
  onSave,
  onDelete,
  deleteLabel,
}: {
  saveLabel: string;
  canSave: boolean;
  onSave: () => void;
  onDelete?: () => void;
  deleteLabel?: string;
}) {
  return (
    <div className="mt-6 flex flex-col gap-3">
      <PrimaryButton onClick={onSave} disabled={!canSave}>
        {saveLabel}
      </PrimaryButton>
      {onDelete && (
        <SecondaryButton onClick={onDelete} className="border-danger text-danger">
          {deleteLabel}
        </SecondaryButton>
      )}
    </div>
  );
}

/** Native date picker (the best one on both Android and iOS) with the full date read back. */
export function DateEditor({
  initial,
  label,
  onSave,
}: {
  initial: string | null;
  label: string;
  onSave: (iso: string) => void;
}) {
  const [value, setValue] = useState(initial ?? "");
  const id = useId();
  const valid = value !== "" && isValid(parseISO(value));
  return (
    <div>
      <label htmlFor={id} className="mb-2 block text-[15px] font-medium text-ink-dim">
        {label}
      </label>
      <input
        id={id}
        type="date"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        className={inputClass}
      />
      <p className="mt-3 min-h-7 text-[21px] leading-[1.45]" aria-live="polite">
        {valid ? longDate(value) : "Pick a date"}
      </p>
      <Actions saveLabel="Use this date" canSave={valid} onSave={() => onSave(value)} />
    </div>
  );
}

/** One line of text (purpose, a court direction) with optional one-tap suggestions. */
export function TextEditor({
  initial,
  label,
  placeholder,
  suggestions = [],
  saveLabel,
  onSave,
  onDelete,
}: {
  initial: string | null;
  label: string;
  placeholder: string;
  suggestions?: string[];
  saveLabel: string;
  onSave: (text: string) => void;
  onDelete?: () => void;
}) {
  const [value, setValue] = useState(initial ?? "");
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-2 block text-[15px] font-medium text-ink-dim">
        {label}
      </label>
      <textarea
        id={id}
        rows={2}
        value={value}
        placeholder={placeholder}
        onChange={(e) => setValue(e.target.value)}
        className={cn(inputClass, "resize-none")}
      />
      {suggestions.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {suggestions.map((s) => {
            const on = value.trim().toLowerCase() === s.toLowerCase();
            return (
              <button
                key={s}
                type="button"
                aria-pressed={on}
                onClick={() => setValue(s)}
                className={cn(
                  "flex min-h-11 items-center gap-1 rounded-full border px-4 text-[15px] font-medium transition-colors duration-300",
                  on ? "border-accent bg-accent text-on-accent" : "border-line bg-pill text-ink",
                )}
              >
                {on && <Check aria-hidden="true" className="size-4" />}
                {s}
              </button>
            );
          })}
        </div>
      )}
      <Actions
        saveLabel={saveLabel}
        canSave={value.trim() !== ""}
        onSave={() => onSave(value)}
        onDelete={onDelete}
        deleteLabel="Remove it"
      />
    </div>
  );
}

/** A task and who it belongs to: the lawyer, the client or the opposite party. */
export function TaskEditor({
  initialDescription,
  initialOwner,
  onSave,
  onDelete,
}: {
  initialDescription: string;
  initialOwner: TaskOwner | null;
  onSave: (description: string, owner: TaskOwner) => void;
  onDelete?: () => void;
}) {
  const [description, setDescription] = useState(initialDescription);
  const [owner, setOwner] = useState<TaskOwner | null>(initialOwner);
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-2 block text-[15px] font-medium text-ink-dim">
        What needs doing
      </label>
      <textarea
        id={id}
        rows={2}
        value={description}
        placeholder="Bring the rent receipts"
        onChange={(e) => setDescription(e.target.value)}
        className={cn(inputClass, "resize-none")}
      />
      <p className="mt-4 mb-2 text-[15px] font-medium text-ink-dim">Who does it</p>
      <Segmented label="Who does it" options={OWNERS} value={owner} onChange={setOwner} />
      <Actions
        saveLabel="Save task"
        canSave={description.trim() !== "" && owner !== null}
        onSave={() => owner && onSave(description, owner)}
        onDelete={onDelete}
        deleteLabel="Remove task"
      />
    </div>
  );
}

/**
 * Choose between the cases matching found. When the lawyer tapped one case on Today but the
 * update names another, each says where it came from. Searching the whole list comes with
 * the Cases API.
 */
export function CaseEditor({
  candidates,
  selected,
  onPick,
  tappedId,
  heardId,
}: {
  candidates: CaseCandidate[];
  selected: string | null;
  onPick: (caseId: string) => void;
  tappedId?: string;
  heardId?: string;
}) {
  const source = (id: string) =>
    id === tappedId ? "Tapped on Today" : id === heardId ? "Named in the update" : null;
  if (candidates.length === 0) {
    return (
      <p className="text-[17px] leading-[1.45] text-ink-dim">
        No case in your diary matched this update. Picking from your full case list arrives with the
        Cases screen.
      </p>
    );
  }
  return (
    <ul className="border-b border-line">
      {candidates.map((c) => {
        const on = c.case_id === selected;
        return (
          <li key={c.case_id} className="border-t border-line">
            <button
              type="button"
              aria-pressed={on}
              onClick={() => onPick(c.case_id)}
              className="flex min-h-16 w-full items-center justify-between gap-4 py-3 text-left"
            >
              <span className="flex flex-col gap-0.5">
                <span className="text-lg font-medium">{c.title}</span>
                <span className="text-[15px] font-medium text-ink-dim">
                  {c.case_number ?? "No case number"}
                </span>
                {source(c.case_id) && (
                  <span className="text-[13px] font-semibold text-stamp">{source(c.case_id)}</span>
                )}
              </span>
              <span
                aria-hidden="true"
                className={cn(
                  "flex size-7 shrink-0 items-center justify-center rounded-full border-[1.5px]",
                  on ? "border-accent bg-accent text-on-accent" : "border-ink-dim",
                )}
              >
                {on && <Check className="size-4" strokeWidth={2.6} />}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
