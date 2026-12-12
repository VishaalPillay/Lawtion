import { type FormEvent, useId, useState } from "react";
import { PrimaryButton } from "@/components/ui/PillButton";
import { type DiaryCase, useUpdateCase } from "@/features/diary/diary";

/** Add the case number once the matter is filed, or correct a slip in it. */
export function CaseNumberForm({ c, onDone }: { c: DiaryCase; onDone: () => void }) {
  const [number, setNumber] = useState(c.caseNumber);
  const save = useUpdateCase();
  const id = useId();
  const typed = number.trim();
  const ready = typed !== "" && typed !== c.caseNumber && !save.isPending;
  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    if (ready) save.mutate({ caseId: c.id, patch: { case_number: typed } }, { onSuccess: onDone });
  };
  return (
    <form onSubmit={submit} className="pt-1">
      <label htmlFor={id} className="mb-2 block text-[15px] font-medium text-ink-dim">
        As it is written on the file
      </label>
      <input
        id={id}
        value={number}
        maxLength={100}
        autoComplete="off"
        autoCapitalize="characters"
        enterKeyHint="done"
        placeholder="O.S. No. 412 of 2025"
        onChange={(e) => setNumber(e.target.value)}
        className="h-14 w-full rounded-[16px] border border-line bg-ground px-4 text-[19px] outline-none placeholder:text-ink-dim focus:border-ink"
      />
      {save.isError && (
        <p role="alert" className="mt-4 text-[15px] font-medium text-danger">
          {save.error.message}. Nothing was changed.
        </p>
      )}
      <div className="mt-7">
        <PrimaryButton onClick={() => submit()} disabled={!ready}>
          {save.isPending ? "Saving…" : "Save the number"}
        </PrimaryButton>
      </div>
    </form>
  );
}
