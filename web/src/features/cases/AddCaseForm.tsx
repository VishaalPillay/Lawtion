import { type FormEvent, useId, useState } from "react";
import { PrimaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import { type NewCase, useAddCase } from "@/features/diary/diary";
import { LANGUAGES } from "@/features/messages/compose";

const inputClass =
  "w-full rounded-[12px] border border-line bg-ground px-4 py-3 text-[17px] text-ink outline-none focus:border-ink";

const EMPTY: NewCase = {
  caseNumber: "",
  petitioner: "",
  respondent: "",
  category: "",
  courtName: "",
  courtHall: "",
  clientName: "",
  clientPhone: "",
  clientLanguage: "ta",
  nextDate: null,
};

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: (id: string) => React.ReactNode;
}) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-[15px] font-medium text-ink-dim">
        {label}
        {hint && <span className="font-normal"> · {hint}</span>}
      </label>
      {children(id)}
    </div>
  );
}

/**
 * Quick-add a case: the minimum a diary needs. The case number and both parties are required;
 * everything else can come later. Saved on this device until POST /api/cases exists.
 */
export function AddCaseForm({ onAdded }: { onAdded: (caseId: string) => void }) {
  const [form, setForm] = useState<NewCase>(EMPTY);
  const add = useAddCase();
  const set = <K extends keyof NewCase>(key: K, value: NewCase[K]) =>
    setForm((f) => ({ ...f, [key]: value }));
  const ready =
    form.caseNumber.trim() !== "" && form.petitioner.trim() !== "" && form.respondent.trim() !== "";

  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!ready) return;
    const added = await add.mutateAsync(form);
    onAdded(added.id);
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Field label="Case number">
        {(id) => (
          <input
            id={id}
            className={inputClass}
            value={form.caseNumber}
            placeholder="O.S. No. 412 of 2025"
            autoCapitalize="characters"
            onChange={(e) => set("caseNumber", e.target.value)}
          />
        )}
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Petitioner">
          {(id) => (
            <input
              id={id}
              className={inputClass}
              value={form.petitioner}
              onChange={(e) => set("petitioner", e.target.value)}
            />
          )}
        </Field>
        <Field label="Respondent">
          {(id) => (
            <input
              id={id}
              className={inputClass}
              value={form.respondent}
              onChange={(e) => set("respondent", e.target.value)}
            />
          )}
        </Field>
      </div>
      <Field label="Court" hint="optional">
        {(id) => (
          <input
            id={id}
            className={inputClass}
            value={form.courtName}
            placeholder="City Civil Court, Chennai"
            onChange={(e) => set("courtName", e.target.value)}
          />
        )}
      </Field>
      <Field label="Hall" hint="optional">
        {(id) => (
          <input
            id={id}
            className={inputClass}
            value={form.courtHall}
            placeholder="Hall 4"
            onChange={(e) => set("courtHall", e.target.value)}
          />
        )}
      </Field>
      <Field label="Next date" hint="optional">
        {(id) => (
          <input
            id={id}
            type="date"
            className={inputClass}
            value={form.nextDate ?? ""}
            onChange={(e) => set("nextDate", e.target.value || null)}
          />
        )}
      </Field>
      <Field label="Client" hint="optional">
        {(id) => (
          <input
            id={id}
            className={inputClass}
            value={form.clientName}
            autoComplete="off"
            onChange={(e) => set("clientName", e.target.value)}
          />
        )}
      </Field>
      <Field label="Client's WhatsApp number" hint="optional">
        {(id) => (
          <input
            id={id}
            type="tel"
            inputMode="tel"
            className={inputClass}
            value={form.clientPhone}
            placeholder="+91 98000 00000"
            autoComplete="off"
            onChange={(e) => set("clientPhone", e.target.value)}
          />
        )}
      </Field>
      <div className="flex flex-col gap-1.5">
        <span className="text-[15px] font-medium text-ink-dim">Client reads updates in</span>
        <Segmented
          label="Client reads updates in"
          options={LANGUAGES}
          value={form.clientLanguage}
          onChange={(l) => set("clientLanguage", l)}
        />
      </div>
      <p className="text-[15px] leading-[1.45] font-medium text-ink-dim">
        Kept on this device for now. It joins your diary when the cases API is connected.
      </p>
      <PrimaryButton onClick={() => void submit()} disabled={!ready || add.isPending}>
        Add case
      </PrimaryButton>
    </form>
  );
}
