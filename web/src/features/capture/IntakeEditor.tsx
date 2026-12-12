import { isValid, parseISO } from "date-fns";
import { Plus, X } from "lucide-react";
import { createContext, type ReactNode, useContext, useId, useState } from "react";
import { PrimaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import { longDate } from "@/features/confirm/draft";
import { inputClass } from "@/features/confirm/editors";
import type { Schemas } from "@/lib/api/client";
import {
  ALLEGATION_LETTERS,
  ALLEGATIONS_MAX,
  allegationEdits,
  allegationsOf,
  badPhone,
  type Edits,
  type EditTarget,
  feeShown,
  type IntakeDraft,
  kept,
  otherSlot,
  ourSlot,
  phoneText,
  roles,
  type Slot,
  samePerson,
  sideOf,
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
    type: "Case type",
    side: "You act for",
    advocate: "Opposing advocate",
    allegations: "Allegations",
    number: "Case number",
    court: "Court",
    next: "Next date",
    fees: "Fees",
  }[target];
}

/**
 * What differs between the two places these forms open: on a new case being heard ("Use
 * these" only puts them on the card) and on a saved case, where the button saves.
 */
export interface EditorWords {
  action: string;
  /** Shown in an empty field, which must never look like a value. */
  empty: string;
  busy?: boolean;
  error?: string | null;
}
const Words = createContext<EditorWords>({ action: "Use these", empty: "Not said" });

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

export function Text({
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
  const { empty } = useContext(Words);
  /** A phone is only called wrong once the lawyer has finished typing it. */
  const [left, setLeft] = useState(false);
  const wrong = kind === "tel" && left && badPhone(value);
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
            placeholder={empty}
            aria-invalid={wrong || undefined}
            onFocus={() => setLeft(false)}
            onBlur={() => setLeft(true)}
            onChange={(e) =>
              onChange(kind === "rupees" ? e.target.value.replace(/[^\d]/g, "") : e.target.value)
            }
            className={kind === "rupees" ? `${inputClass} pl-9` : inputClass}
          />
          {wrong && (
            <p role="alert" className="mt-2 text-[15px] leading-[1.45] font-medium text-danger">
              {BAD_PHONE}
            </p>
          )}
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

export function Use({ onClick, disabled = false }: { onClick: () => void; disabled?: boolean }) {
  const { action, busy, error } = useContext(Words);
  return (
    <>
      {error && (
        <p role="alert" className="mt-4 text-[15px] leading-[1.45] font-medium text-danger">
          {error}
        </p>
      )}
      <div className="mt-7">
        <PrimaryButton onClick={onClick} disabled={disabled || busy}>
          {busy ? "Saving…" : action}
        </PrimaryButton>
      </div>
    </>
  );
}

export const BAD_PHONE = "A phone number has 10 digits. Outside India, start with + and the code.";

export const EditorWording = Words.Provider;

const rupeesIn = (paise: number | null | undefined) => (paise == null ? "" : String(paise / 100));
const paiseOf = (rupees: string) => (rupees === "" ? null : Number(rupees) * 100);

/** One party with all their details: what is asked depends on whose side they are on. */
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
  // A client who isn't this party ("his brother came") keeps their own name field.
  const heardClient = draft.client_name?.value ?? null;
  const apart =
    samePerson(heardClient, draft[slot]?.value) ||
    (ours !== slot && samePerson(heardClient, draft[otherSlot(slot)]?.value))
      ? null
      : heardClient;
  const [name, setName] = useState(draft[slot]?.value ?? "");
  const [whose, setWhose] = useState<Whose | null>(heardWhose);
  const [client, setClient] = useState(apart ?? "");
  const [phone, setPhone] = useState(phoneText(draft.client_phone?.value) ?? "");
  const [language, setLanguage] = useState(draft.client_language?.value ?? null);
  const [theirPhone, setTheirPhone] = useState(phoneText(draft.opposite_party_phone?.value) ?? "");
  const [advocate, setAdvocate] = useState(draft.opposite_advocate?.value ?? "");
  const [advocatePhone, setAdvocatePhone] = useState(
    phoneText(draft.opposite_advocate_phone?.value) ?? "",
  );
  const save = () => {
    const edits: Edits = { [slot]: kept(draft[slot], name) };
    if (whose !== null) {
      const ourParty = whose === "ours" ? slot : otherSlot(slot);
      const criminal = named.petitioner === "Complainant";
      edits.our_side = kept(draft.our_side, sideOf(ourParty, criminal));
    }
    if (whose === "ours") {
      // The client is the party unless someone else was named as the client.
      edits.client_name = kept(draft.client_name, apart !== null && client.trim() ? client : name);
      edits.client_phone = kept(draft.client_phone, toE164(phone));
      edits.client_language = kept(draft.client_language, language);
    }
    if (whose === "theirs") {
      edits.opposite_party_phone = kept(draft.opposite_party_phone, toE164(theirPhone));
      edits.opposite_advocate = kept(draft.opposite_advocate, advocate);
      edits.opposite_advocate_phone = kept(draft.opposite_advocate_phone, toE164(advocatePhone));
    }
    onSave(edits);
  };
  return (
    <>
      <Text label="Name or organisation" value={name} onChange={setName} />
      <Choice label="Whose side" options={WHOSE} value={whose} onChange={setWhose} />
      {whose === "ours" && (
        <>
          {apart !== null && <Text label="Client's name" value={client} onChange={setClient} />}
          <Text label="Phone" kind="tel" value={phone} onChange={setPhone} />
          <Choice label="Messages in" options={LANGUAGES} value={language} onChange={setLanguage} />
        </>
      )}
      {whose === "theirs" && (
        <>
          <Text label="Phone" kind="tel" value={theirPhone} onChange={setTheirPhone} />
          <Text label="Their advocate" value={advocate} onChange={setAdvocate} />
          <Text
            label="Their advocate's phone"
            kind="tel"
            value={advocatePhone}
            onChange={setAdvocatePhone}
          />
        </>
      )}
      <Use
        disabled={
          (whose === "ours" && badPhone(phone)) ||
          (whose === "theirs" && (badPhone(theirPhone) || badPhone(advocatePhone)))
        }
        onClick={save}
      />
    </>
  );
}

/** The client on their own, only while it isn't known which party they are. */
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
        disabled={badPhone(phone)}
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

function TypeForm({ draft, onSave }: { draft: IntakeDraft; onSave: (e: Edits) => void }) {
  const [type, setType] = useState(draft.case_type?.value ?? null);
  return (
    <>
      <Choice label="Case type" options={CASE_TYPES} value={type} onChange={setType} />
      <Use onClick={() => onSave({ case_type: kept(draft.case_type, type) })} />
    </>
  );
}

/** Which party is ours, on its own: while neither is marked. */
function SideForm({ draft, onSave }: { draft: IntakeDraft; onSave: (e: Edits) => void }) {
  const named = roles(draft.our_side?.value, draft.case_type?.value);
  const [slot, setSlot] = useState(ourSlot(draft.our_side?.value));
  const name = slot && draft[slot]?.value;
  return (
    <>
      <Choice
        label="Your client is the"
        options={[
          { value: "petitioner", label: named.petitioner },
          { value: "respondent", label: named.respondent },
        ]}
        value={slot}
        onChange={setSlot}
      />
      <p className="mt-3 min-h-7 text-[21px] leading-[1.45]" aria-live="polite">
        {name}
      </p>
      <Use
        disabled={slot === null}
        onClick={() =>
          slot &&
          onSave({
            our_side: kept(draft.our_side, sideOf(slot, named.petitioner === "Complainant")),
          })
        }
      />
    </>
  );
}

function AdvocateForm({ draft, onSave }: { draft: IntakeDraft; onSave: (e: Edits) => void }) {
  const [name, setName] = useState(draft.opposite_advocate?.value ?? "");
  const [phone, setPhone] = useState(phoneText(draft.opposite_advocate_phone?.value) ?? "");
  return (
    <>
      <Text label="Name" value={name} onChange={setName} />
      <Text label="Phone" kind="tel" value={phone} onChange={setPhone} />
      <Use
        disabled={badPhone(phone)}
        onClick={() =>
          onSave({
            opposite_advocate: kept(draft.opposite_advocate, name),
            opposite_advocate_phone: kept(draft.opposite_advocate_phone, toE164(phone)),
          })
        }
      />
    </>
  );
}

/** One allegation a line: reword it, take it off, or add another. */
function AllegationsForm({ draft, onSave }: { draft: IntakeDraft; onSave: (e: Edits) => void }) {
  const { empty } = useContext(Words);
  const [lines, setLines] = useState(() => {
    const heard = allegationsOf(draft);
    return (heard.length ? heard : [""]).map((text, id) => ({ id, text }));
  });
  const over = Math.max(...lines.map((l) => l.text.trim().length), 0) - ALLEGATION_LETTERS;
  return (
    <>
      <ol className="mt-3 flex flex-col gap-2">
        {lines.map((l, i) => (
          <li key={l.id} className="relative">
            <input
              aria-label={`Allegation ${i + 1}`}
              autoComplete="off"
              value={l.text}
              placeholder={empty}
              onChange={(e) =>
                setLines((all) =>
                  all.map((x) => (x.id === l.id ? { ...x, text: e.target.value } : x)),
                )
              }
              className={`${inputClass} pr-14`}
            />
            <button
              type="button"
              aria-label={`Remove allegation ${i + 1}`}
              onClick={() => setLines((all) => all.filter((x) => x.id !== l.id))}
              className="absolute inset-y-0 right-0 flex w-12 items-center justify-center text-ink-dim"
            >
              <X aria-hidden="true" className="size-5" />
            </button>
          </li>
        ))}
      </ol>
      {lines.length < ALLEGATIONS_MAX && (
        <button
          type="button"
          onClick={() =>
            setLines((all) => [...all, { id: Math.max(-1, ...all.map((x) => x.id)) + 1, text: "" }])
          }
          className="mt-2 flex min-h-12 items-center gap-2 text-[17px] font-medium"
        >
          <Plus aria-hidden="true" className="size-5 text-ember" />
          Add another
        </button>
      )}
      {over > 0 && (
        <p role="alert" className="mt-1 text-[15px] leading-[1.45] font-medium text-danger">
          Too long to file by {over} {over === 1 ? "letter" : "letters"}: shorten a line.
        </p>
      )}
      <Use
        disabled={over > 0 || lines.length > ALLEGATIONS_MAX}
        onClick={() =>
          onSave(
            allegationEdits(
              draft,
              lines.map((l) => l.text),
            ),
          )
        }
      />
    </>
  );
}

function NumberForm({ draft, onSave }: { draft: IntakeDraft; onSave: (e: Edits) => void }) {
  const [number, setNumber] = useState(draft.case_number?.value ?? "");
  return (
    <>
      <Text label="Case number" value={number} onChange={setNumber} />
      <Use onClick={() => onSave({ case_number: kept(draft.case_number, number) })} />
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
  const [kind, setKind] = useState(feeShown(draft).kind);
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
 * not given. Nothing is saved to the diary from here: only "File it" does that.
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
    case "type":
      return <TypeForm {...props} />;
    case "side":
      return <SideForm {...props} />;
    case "advocate":
      return <AdvocateForm {...props} />;
    case "allegations":
      return <AllegationsForm {...props} />;
    case "number":
      return <NumberForm {...props} />;
    case "court":
      return <CourtForm {...props} />;
    case "next":
      return <NextDateForm {...props} />;
    case "fees":
      return <FeesForm {...props} />;
  }
}
