import { useState } from "react";
import { Sheet } from "@/components/ui/Sheet";
import { EditorWording, editTitle, IntakeEditor, Text, Use } from "@/features/capture/IntakeEditor";
import {
  badPhone,
  type Edits,
  type EditTarget,
  phoneText,
  toE164,
} from "@/features/capture/intakeEdits";
import { type CaseContact, type DiaryCase, useUpdateCase } from "@/features/diary/diary";
import { FeeForm, RupeesField } from "@/features/money/CaseMoney";
import { paiseFromText } from "@/features/money/money";
import type { Schemas } from "@/lib/api/client";
import { CaseNumberForm } from "./CaseNumberForm";
import { draftOf, patchOf } from "./caseEdits";

/** What a tap on a line of the file opens. */
export type CaseEdit =
  | Exclude<EditTarget, "next">
  | "advance"
  | "matter"
  | { contact: CaseContact };

function titleOf(edit: CaseEdit, c: DiaryCase): string {
  if (typeof edit === "object") return edit.contact.relation || "Contact";
  if (edit === "advance") return "Advance";
  if (edit === "fees") return "The fee";
  if (edit === "matter") return "Matter";
  return editTitle(edit, draftOf(c));
}

/** Saves a change to the case, keeping the sheet open with what was typed if it fails. */
function useSave(c: DiaryCase, onDone: () => void) {
  const update = useUpdateCase();
  return {
    save: (patch: Schemas["CasePatch"] | null) =>
      patch ? update.mutate({ caseId: c.id, patch }, { onSuccess: onDone }) : onDone(),
    words: {
      action: "Save",
      empty: "Not added yet",
      busy: update.isPending,
      error: update.error ? `${update.error.message} Nothing was changed.` : null,
    },
  };
}

/** The new case's own forms, on a case already in the diary: the button saves. */
function DetailsForm({
  c,
  target,
  onDone,
}: {
  c: DiaryCase;
  target: EditTarget;
  onDone: () => void;
}) {
  const { save, words } = useSave(c, onDone);
  const [draft] = useState(() => draftOf(c));
  const [blank, setBlank] = useState(false);
  const onSave = (edits: Edits) => {
    const wiped = [edits.petitioner, edits.respondent].some((v) => v && !v.value);
    setBlank(wiped);
    if (!wiped) save(patchOf(c, edits));
  };
  return (
    <EditorWording
      value={{
        ...words,
        error: blank ? "A case needs both parties: add their name." : words.error,
      }}
    >
      <IntakeEditor target={target} draft={draft} onSave={onSave} />
    </EditorWording>
  );
}

function ContactForm({
  c,
  contact,
  onDone,
}: {
  c: DiaryCase;
  contact: CaseContact;
  onDone: () => void;
}) {
  const { save, words } = useSave(c, onDone);
  const [name, setName] = useState(contact.name);
  const [relation, setRelation] = useState(contact.relation);
  const [phone, setPhone] = useState(phoneText(contact.phone) ?? "");
  return (
    <EditorWording value={words}>
      <Text label="Name" value={name} onChange={setName} />
      <Text label="Who they are" value={relation} onChange={setRelation} />
      <Text label="Phone" kind="tel" value={phone} onChange={setPhone} />
      <Use
        disabled={(!name.trim() && !phone.trim()) || badPhone(phone)}
        onClick={() =>
          save({
            contact: {
              id: contact.id,
              name: name.trim() || null,
              role: contact.role,
              relation: relation.trim() || null,
              phone: toE164(phone) || null,
            },
          })
        }
      />
    </EditorWording>
  );
}

/** What the dispute is about, in a few words. */
function MatterForm({ c, onDone }: { c: DiaryCase; onDone: () => void }) {
  const { save, words } = useSave(c, onDone);
  const [matter, setMatter] = useState(c.category);
  const typed = matter.trim();
  return (
    <EditorWording value={words}>
      <Text label="What it is about" value={matter} onChange={setMatter} />
      <Use
        disabled={typed.length > 100}
        onClick={() => save(typed === c.category ? null : { category: typed || null })}
      />
    </EditorWording>
  );
}

/** The advance agreed. Receiving it is a payment, recorded under Fees. */
function AdvanceForm({ c, onDone }: { c: DiaryCase; onDone: () => void }) {
  const { save, words } = useSave(c, onDone);
  const was = c.advancePaise;
  const [text, setText] = useState(was ? String(was / 100) : "");
  const paise = text.trim() === "" ? null : paiseFromText(text);
  return (
    <EditorWording value={words}>
      <RupeesField label="Advance agreed" value={text} onChange={setText} />
      <p className="mt-3 text-[15px] leading-[1.45] font-medium text-ink-dim">
        This is the amount agreed. Once you have it, tap Record a payment under Fees.
      </p>
      <Use
        disabled={text.trim() !== "" && !paise}
        onClick={() => save(paise === was ? null : { advance_paise: paise })}
      />
    </EditorWording>
  );
}

/** The sheet for adding or correcting one detail of a saved case. */
export function CaseEditSheet({
  c,
  edit,
  onClose,
}: {
  c: DiaryCase;
  edit: CaseEdit | null;
  onClose: () => void;
}) {
  return (
    <Sheet open={edit !== null} title={edit ? titleOf(edit, c) : ""} onClose={onClose}>
      {edit === null ? null : typeof edit === "object" ? (
        <ContactForm c={c} contact={edit.contact} onDone={onClose} />
      ) : edit === "number" ? (
        <CaseNumberForm c={c} onDone={onClose} />
      ) : edit === "fees" ? (
        <FeeForm c={c} onDone={onClose} />
      ) : edit === "matter" ? (
        <MatterForm c={c} onDone={onClose} />
      ) : edit === "advance" ? (
        <AdvanceForm c={c} onDone={onClose} />
      ) : (
        <DetailsForm c={c} target={edit} onDone={onClose} />
      )}
    </Sheet>
  );
}
