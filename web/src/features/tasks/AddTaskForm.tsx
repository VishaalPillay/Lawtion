import { useId, useState } from "react";
import { PrimaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import { OWNERS, type TaskOwner } from "@/features/confirm/draft";
import { useAddTask } from "@/features/money/money";

/** A task added by hand to one case: what, whose, and (optionally) by when. */
export function AddTaskForm({ caseId, onDone }: { caseId: string; onDone: () => void }) {
  const [description, setDescription] = useState("");
  const [owner, setOwner] = useState<TaskOwner | null>("lawyer");
  const [due, setDue] = useState("");
  const add = useAddTask();
  const whatId = useId();
  const dueId = useId();
  const ready = description.trim() !== "" && owner !== null;
  return (
    <div className="pt-1">
      <label htmlFor={whatId} className="mb-2 block text-[15px] font-medium text-ink-dim">
        What needs doing
      </label>
      <textarea
        id={whatId}
        rows={3}
        value={description}
        maxLength={1000}
        onChange={(e) => setDescription(e.target.value)}
        placeholder="Get the certified copy of the order"
        className="w-full resize-none rounded-[16px] border border-line bg-ground p-4 text-[17px] leading-[1.45] outline-none placeholder:text-ink-dim focus:border-ink"
      />
      <p className="mt-5 mb-2 text-[15px] font-medium text-ink-dim">Whose task</p>
      <Segmented label="Whose task" options={OWNERS} value={owner} onChange={setOwner} />
      <label htmlFor={dueId} className="mt-5 mb-2 block text-[15px] font-medium text-ink-dim">
        Before (optional)
      </label>
      <input
        id={dueId}
        type="date"
        value={due}
        onChange={(e) => setDue(e.target.value)}
        className="h-14 w-full rounded-[16px] border border-line bg-ground px-4 text-[17px] outline-none focus:border-ink"
      />
      {add.isError && (
        <p role="alert" className="mt-4 text-[15px] font-medium text-danger">
          {add.error.message}. Nothing was saved.
        </p>
      )}
      <div className="mt-7">
        <PrimaryButton
          disabled={!ready || add.isPending}
          onClick={() =>
            owner &&
            add.mutate(
              { case_id: caseId, owner, description: description.trim(), due_before: due || null },
              { onSuccess: onDone },
            )
          }
        >
          {add.isPending ? "Adding…" : "Add the task"}
        </PrimaryButton>
      </div>
    </div>
  );
}
