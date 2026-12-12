import { isValid, parseISO } from "date-fns";
import { type ReactNode, useId, useState } from "react";
import { PrimaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import { longDate } from "@/features/confirm/draft";
import { inputClass } from "@/features/confirm/editors";
import type { Schemas } from "@/lib/api/client";
import {
  type Edits,
  type EditTarget,
  type IntakeDraft,
  kept,
  ourSlot,
  phoneText,
  roles,
  type Slot,
  toE164,
} from "./intakeEdits";

type S = Schemas;

const LANGUAGES: { value: S["Language"]; label: string }[] = [
  { value: "ta", label: "Tamil" },
  { value: "hi", label: "Hindi" },
  { value: "en", label: "English" },
];
const CASE_TYPES: { value: S["CaseType"]; label: string }[] = [
  { value: "civil", label: "Civil" },
  { value: "criminal", label: "Criminal" },
  { value: "family", label: "Family" },
];
const FEE_KINDS: { value: S["FeeKind"]; label: string }[] = [
  { value: "per_appearance", label: "Per hearing" },
  { value: "fixed", label: "Fixed" },
  { value: "per_stage", label: "By stage" },
];
const ADVANCE: { value: S["AdvanceStatus"]; label: string }[] = [
  { value: "paid", label: "Paid" },
  { value: "not_paid", label: "Not paid yet" },
];
type Whose = "ours" | "theirs";
const WHOSE: { value: Whose; label: string }[] = [
  { value: "ours", label: "Our client" },
  { value: "theirs", label: "Opposing party" },
];

/** The sheet's heading for each tap. */
export function editTitle(target: EditTarget, draft: IntakeDraft): string {
  if (target === "petitioner" || target === "respondent")
    return roles(draft.our_side?.value, draft.case_type?.value)[target];
  return {
    client: "Client",
    opposing: "Opposing party",
    case: "Case",
    court: "Court",
    next: "Next date",
    fees: "Fees",
  }[target];
}

function Labelled({ label, children }: { label: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="mt-5 first:mt-3">
      <label htmlFor={id} className="mb-2 block text-[15px] font-medium text-ink-dim">
        {label}
      </label>
      {children(id)}
    </div>
  );
}

function Text({
  label,
  value,
  onChange,
  kind = "text",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  kind?: "text" | "tel" | "rupees";
}) {
  return (
    <Labelled label={label}>
      {(id) => (
        <div className="relative">
          {kind === "rupees" && (
            <span
              aria-hidden="true"
              className="pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-[17px] text-ink-dim"
            >
              ₹
            </span>
          )}
          <input
            id={id}
            type={kind === "tel" ? "tel" : "text"}
            inputMode={kind === "rupees" ? "numeric" : kind === "tel" ? "tel" : undefined}
            autoComplete="off"
            value={value}
            // An empty field says so; an example value here could pass for one heard.
            placeholder="Not said"
            onChange={(e) =>
              onChange(kind === "rupees" ? e.target.value.replace(/[^\d]/g, "") : e.target.value)
            }
            className={kind === "rupees" ? `${inputClass} pl-9` : inputClass}
          />
        </div>
      )}
    </Labelled>
  );
}

function Choice<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { value: T; label: string }[];
  value: T | null;
  onChange: (v: T) => void;
}) {
  return (
    <div className="mt-5 first:mt-3">
      <p className="mb-2 text-[15px] font-medium text-ink-dim">{label}</p>
      <Segmented label={label} options={options} value={value} onChange={onChange} />
    </div>
  );
}

function Use({ onClick, disabled = false }: { onClick: () => void; disabled?: boolean }) {
  return (
    <div className="mt-7">
      <PrimaryButton onClick={onClick} disabled={disabled}>
        Use these
      </PrimaryButton>
    </div>
  );
}

const rupeesIn = (paise: number | null | undefined) => (paise == null ? "" : String(paise / 100));
const paiseOf = (rupees: string) => (rupees === "" ? null : Number(rupees) * 100);

function PartyForm({
  slot,
  draft,
  onSave,
}: {
  slot: Slot;
  draft: IntakeDraft;
  onSave: (e: Edits) => void;
}) {
  const side = draft.our_side?.value;
  const named = roles(side, draft.case_type?.value);
  const ours = ourSlot(side);
  const heardWhose: Whose | null = ours === null ? null : ours === slot ? "ours" : "theirs";
  const [name, setName] = useState(draft[slot]?.value ?? "");
  const [whose, setWhose] = useState<Whose | null>(heardWhose);
  const save = () => {
    const edits: Edits = { [slot]: kept(draft[slot], name) };
    if (whose !== null) {
      const ourParty: Slot =
        whose === "ours" ? slot : slot === "petitioner" ? "respondent" : "petitioner";
      const criminal = named.petitioner === "Complainant";
      const value: S["OurSide"] = criminal
        ? ourParty === "petitioner"
          ? "complainant"
          : "accused"
        : ourParty;
      edits.our_side = kept(draft.our_side, value);
    }
    onSave(edits);
  };
  return (
    <>
      <Text label="Name" value={name} onChange={setName} />
      <Choice label="Whose side" options={WHOSE} value={whose} onChange={setWhose} />
      <Use onClick={save} />
    </>
  );
}

function ClientForm({ draft, onSave }: { draft: IntakeDraft; onSave: (e: Edits) => void }) {
  const [name, setName] = useState(draft.client_name?.value ?? "");
  const [phone, setPhone] = useState(phoneText(draft.client_phone?.value) ?? "");
  const [language, setLanguage] = useState(draft.client_language?.value ?? null);
  return (
    <>
      <Text label="Name" value={name} onChange={setName} />
      <Text label="Phone" kind="tel" value={phone} onChange={setPhone} />
      <Choice label="Messages in" options={LANGUAGES} value={language} onChange={setLanguage} />
      <Use
        onClick={() =>
          onSave({
            client_name: kept(draft.client_name, name),
            client_phone: kept(draft.client_phone, toE164(phone)),
            client_language: kept(draft.client_language, language),
          })
        }
      />
    </>
  );
}

function OpposingForm({ draft, onSave }: { draft: IntakeDraft; onSave: (e: Edits) => void }) {
  const [advocate, setAdvocate] = useState(draft.opposite_advocate?.value ?? "");
  const [phone, setPhone] = useState(phoneText(draft.opposite_advocate_phone?.value) ?? "");
  return (
    <>
      <Text label="Their advocate" value={advocate} onChange={setAdvocate} />
      <Text label="Their advocate's phone" kind="tel" value={phone} onChange={setPhone} />
      <Use
        onClick={() =>
          onSave({
            opposite_advocate: kept(draft.opposite_advocate, advocate),
            opposite_advocate_phone: kept(draft.opposite_advocate_phone, toE164(phone)),
          })
        }
      />
    </>
  );
}

function CaseForm({ draft, onSave }: { draft: IntakeDraft; onSave: (e: Edits) => void }) {
  const [type, setType] = useState(draft.case_type?.value ?? null);
  const [matter, setMatter] = useState(draft.category?.value ?? "");
  const [number, setNumber] = useState(draft.case_number?.value ?? "");
  return (
    <>
      <Choice label="Case type" options={CASE_TYPES} value={type} onChange={setType} />
      <Text label="Matter" value={matter} onChange={setMatter} />
      <Text label="Case number" value={number} onChange={setNumber} />
      <Use
        onClick={() =>
          onSave({
            case_type: kept(draft.case_type, type),
            category: kept(draft.category, matter),
            case_number: kept(draft.case_number, number),
          })
        }
      />
    </>
  );
}

function CourtForm({ draft, onSave }: { draft: IntakeDraft; onSave: (e: Edits) => void }) {
  const [court, setCourt] = useState(draft.court_name?.value ?? "");
  const [hall, setHall] = useState(draft.court_hall?.value ?? "");
  return (
    <>
      <Text label="Court" value={court} onChange={setCourt} />
      <Text label="Hall" value={hall} onChange={setHall} />
      <Use
        onClick={() =>
          onSave({
            court_name: kept(draft.court_name, court),
            court_hall: kept(draft.court_hall, hall),
          })
        }
      />
    </>
  );
}

function NextDateForm({ draft, onSave }: { draft: IntakeDraft; onSave: (e: Edits) => void }) {
  const [date, setDate] = useState(draft.next_date?.value ?? "");
  const valid = date !== "" && isValid(parseISO(date));
  return (
    <>
      <Labelled label="Next date">
        {(id) => (
          <input
            id={id}
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            className={inputClass}
          />
        )}
      </Labelled>
      <p className="mt-3 min-h-7 text-[21px] leading-[1.45]" aria-live="polite">
        {valid ? longDate(date) : "Pick a date"}
      </p>
      <Use
        disabled={!valid && date !== ""}
        onClick={() => onSave({ next_date: kept(draft.next_date, valid ? date : null) })}
      />
    </>
  );
}

function FeesForm({ draft, onSave }: { draft: IntakeDraft; onSave: (e: Edits) => void }) {
  const fee = draft.fee;
  const [kind, setKind] = useState(fee?.kind?.value ?? null);
  const [each, setEach] = useState(rupeesIn(fee?.appearance_fee_paise?.value));
  const [total, setTotal] = useState(rupeesIn(fee?.total_paise?.value));
  const [advance, setAdvance] = useState(rupeesIn(draft.advance_paise?.value));
  const heardPaid = draft.advance_status?.value;
  const [paid, setPaid] = useState<S["AdvanceStatus"] | null>(
    heardPaid === "not_said" ? null : (heardPaid ?? null),
  );
  return (
    <>
      <Choice label="Fee" options={FEE_KINDS} value={kind} onChange={setKind} />
      <Text label="Each hearing" kind="rupees" value={each} onChange={setEach} />
      <Text label="In all" kind="rupees" value={total} onChange={setTotal} />
      <Text label="Advance" kind="rupees" value={advance} onChange={setAdvance} />
      {advance !== "" && (
        <Choice label="Advance paid?" options={ADVANCE} value={paid} onChange={setPaid} />
      )}
      <Use
        onClick={() =>
          onSave({
            "fee.kind": kept(fee?.kind, kind),
            "fee.appearance_fee_paise": kept(fee?.appearance_fee_paise, paiseOf(each)),
            "fee.total_paise": kept(fee?.total_paise, paiseOf(total)),
            advance_paise: kept(draft.advance_paise, paiseOf(advance)),
            advance_status:
              advance === ""
                ? { value: null, status: "missing" }
                : paid === null
                  ? (draft.advance_status ?? { value: null, status: "missing" })
                  : kept(draft.advance_status, paid),
          })
        }
      />
    </>
  );
}

/**
 * The form a tap on the new case opens, inside the sheet. "Use these" puts the lawyer's
 * values on the case and clears their flags: the lawyer has looked. A field left empty stays
 * not given. Nothing is saved to the diary from here (saving from the mic is next).
 */
export function IntakeEditor({
  target,
  draft,
  onSave,
}: {
  target: EditTarget;
  draft: IntakeDraft;
  onSave: (edits: Edits) => void;
}) {
  const props = { draft, onSave };
  switch (target) {
    case "petitioner":
    case "respondent":
      return <PartyForm slot={target} {...props} />;
    case "client":
      return <ClientForm {...props} />;
    case "opposing":
      return <OpposingForm {...props} />;
    case "case":
      return <CaseForm {...props} />;
    case "court":
      return <CourtForm {...props} />;
    case "next":
      return <NextDateForm {...props} />;
    case "fees":
      return <FeesForm {...props} />;
  }
}
