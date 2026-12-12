import { PenLine, Plus } from "lucide-react";
import { type ReactNode, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { OutcomeStamp } from "@/features/cases/paper";
import { longDate } from "@/features/confirm/draft";
import { gsap, reducedMotion } from "@/lib/gsap";
import { cn } from "@/lib/utils";
import { Cell, Heard, Mark, OneOf } from "./filePapers";
import {
  allegationsOf,
  allegationsStatus,
  clientApart,
  type Edits,
  type EditTarget,
  feeShown,
  feeWay,
  type IntakeDraft,
  kept,
  otherSlot,
  ourSlot,
  phoneText,
  roles,
  type Slot,
  type Value,
} from "./intakeEdits";
import { rupees } from "./intent";

const CASE_TYPE: Record<string, string> = {
  civil: "Civil",
  criminal: "Criminal",
  family: "Family",
};
const LANGUAGE: Record<string, string> = { en: "English", ta: "Tamil", hi: "Hindi" };

/** A phone number never breaks across lines: "+91 98410 55555" stays whole. */
const whole = (e164: string | null | undefined) => phoneText(e164)?.replace(/ /g, "\u00a0") ?? null;

const sentence = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/**
 * A name as large as its folder allows: it steps down until its longest word fits, so
 * "Ramalingam" or கண்ணன் never splits mid-word. Words still wrap at spaces.
 */
function FitName({ name, className }: { name: string; className: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [size, setSize] = useState(29);
  // biome-ignore lint/correctness/useExhaustiveDependencies: refit when the name changes.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || el.clientWidth === 0) return; // not laid out (tests)
    const measure = () => {
      let px = 29;
      el.style.fontSize = `${px}px`;
      while (px > 16 && el.scrollWidth > el.clientWidth + 1) {
        px -= 1;
        el.style.fontSize = `${px}px`;
      }
      setSize(px);
    };
    measure();
    // The pen face is wider than its stand-in: measure again once it has loaded.
    let live = true;
    void document.fonts?.ready.then(() => live && measure());
    return () => {
      live = false;
    };
  }, [name]);
  return (
    <span
      ref={ref}
      className={cn("block [overflow-wrap:normal]", className)}
      style={{ fontSize: size }}
    >
      {name}
    </span>
  );
}

/**
 * One party: the tab of their folder. The open one takes its folder's colour and runs into
 * the details below it (ours ember, theirs paper); the other waits in the dark beside it.
 */
function Tab({
  role,
  field,
  ours,
  open,
  panelId,
  onOpen,
}: {
  role: string;
  field: Value<string> | undefined;
  ours: boolean | null;
  open: boolean;
  panelId: string;
  onOpen: () => void;
}) {
  const name = field?.value ?? null;
  const status = field?.status ?? "missing";
  const whose = ours === true ? "Our client" : ours === false ? "Opposing party" : role;
  const ember = open && ours === true;
  return (
    <button
      type="button"
      data-tile
      aria-pressed={open}
      aria-controls={panelId}
      aria-label={`${whose}: ${name ?? "name not heard"}. Show their details`}
      onClick={onOpen}
      className={cn(
        "flex min-h-[148px] min-w-0 flex-col px-5 pt-[18px] pb-4 text-left transition-colors duration-300 outline-none focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-inset",
        open ? "rounded-t-[24px]" : "mb-1.5 rounded-[24px] bg-surface text-ink",
        ember && "bg-ember text-on-ember",
        open && !ember && "bg-sheet text-print",
      )}
    >
      <span
        className={cn(
          "text-[14px] leading-none font-semibold",
          !open && (ours === true ? "text-ember" : "text-ink-dim"),
        )}
      >
        {whose}
      </span>
      {name ? (
        <FitName
          name={name}
          className="mt-auto pt-5 leading-[1.08] font-light tracking-[-0.035em]"
        />
      ) : (
        <span className="mt-auto pt-5 text-[22px] leading-[1.1] font-light tracking-[-0.03em] opacity-75">
          Not heard
        </span>
      )}
      {ours !== null && (
        <span className="-mr-4 mt-1.5 text-[13px] leading-[1.3] font-medium whitespace-nowrap opacity-75">
          {name && status !== "ok" && open ? (
            <Heard status={status} onEmber={ember}>
              {role}
            </Heard>
          ) : (
            role
          )}
        </span>
      )}
    </button>
  );
}

/** The case type, one only, in rubber stamp: it thumps on again when the lawyer changes it. */
function TypeStamp({ type }: { type: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const was = useRef(type);
  useEffect(() => {
    if (was.current !== type && ref.current && !reducedMotion()) {
      gsap.fromTo(
        ref.current,
        { scale: 2, rotate: -12, autoAlpha: 0 },
        { scale: 1, rotate: 0, autoAlpha: 1, duration: 0.26, ease: "power4.in" },
      );
    }
    was.current = type;
  }, [type]);
  return (
    <span ref={ref} className="shrink-0">
      <span className="sr-only">{CASE_TYPE[type] ?? type}</span>
      <OutcomeStamp tilt={-4}>
        <span className="block px-1 py-1 text-[22px] tracking-[0.1em]">
          {CASE_TYPE[type] ?? type}
        </span>
      </OutcomeStamp>
    </span>
  );
}

const part = "border-t border-print/15 py-5 first:border-t-0";
const heading = "text-[15px] leading-[1.3] font-semibold";

/** A quiet pen at the end of a heading: the part's own edit button. */
function Edit({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      className="-my-3.5 -mr-3.5 grid size-12 shrink-0 place-items-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-current active:bg-print/8"
    >
      <PenLine aria-hidden="true" className="size-[17px] opacity-60" strokeWidth={1.8} />
    </button>
  );
}

/** The fee or the advance: its amount, and the one thing to settle about it on the right. */
function Money({
  label,
  name,
  field,
  under,
  needed = false,
  onEdit,
  children,
}: {
  label: string;
  name: string;
  field: Value<number> | undefined;
  under?: string | null;
  needed?: boolean;
  onEdit: () => void;
  children?: ReactNode;
}) {
  const paise = field?.value ?? null;
  const status = field?.status ?? "missing";
  return (
    <div className="flex items-center justify-between gap-3 py-2.5">
      <div className="relative min-w-0">
        <p className="text-[13px] leading-[1.3] font-medium opacity-75">{label}</p>
        <p className="mt-0.5 text-[27px] leading-[1.15] font-light tracking-[-0.03em]">
          {paise !== null ? (
            <Heard status={status}>{rupees(paise)}</Heard>
          ) : (
            <span className="text-[17px] font-medium tracking-normal">
              {status === "ambiguous" ? (
                <Mark>unclear</Mark>
              ) : needed ? (
                <span className="text-missing">Not heard</span>
              ) : (
                <span className="opacity-75">Add</span>
              )}
            </span>
          )}
        </p>
        {under && <p className="mt-0.5 text-[13px] leading-[1.35] font-medium">{under}</p>}
        <button
          type="button"
          aria-label={`${paise === null ? "Add" : "Change"} ${name}`}
          onClick={onEdit}
          className="absolute -inset-x-2 -inset-y-1 rounded-[12px] outline-none focus-visible:ring-2 focus-visible:ring-print active:bg-print/8"
        />
      </div>
      <div className="shrink-0">{children}</div>
    </div>
  );
}

/**
 * The new case as two plain things on black. A folder with a tab for each party: the open tab
 * runs into that party's details, a tap on the other swaps them. And one sheet for the case:
 * its type stamped on it, the allegations as a list, the fees. Nothing is guessed: what was
 * read from the words and needs a look is under the highlighter, what wasn't heard says so,
 * and what nobody spoke about waits in one line at the foot.
 */
export function IntakeSummary({
  draft,
  onEdit,
  onChange,
}: {
  draft: IntakeDraft;
  /** A detail was tapped: open its form. */
  onEdit: (target: EditTarget) => void;
  /** Something set right here: fixed or variable, paid or not, which side is ours. */
  onChange: (edits: Edits) => void;
}) {
  const side = draft.our_side?.value;
  const ours = ourSlot(side);
  const named = roles(side, draft.case_type?.value);
  // Our client's details show first; a tap on the other tab swaps them.
  const [picked, setPicked] = useState<Slot | null>(null);
  const openSlot = picked ?? ours ?? "petitioner";
  const openOurs = ours === null ? null : ours === openSlot;
  const ember = openOurs === true;
  const panelId = useId();
  const details = useRef<HTMLDivElement>(null);
  const shownSlot = useRef(openSlot);

  useLayoutEffect(() => {
    if (shownSlot.current === openSlot) return;
    shownSlot.current = openSlot;
    if (reducedMotion() || !details.current) return;
    const tween = gsap.fromTo(
      details.current,
      { y: -10, autoAlpha: 0 },
      { y: 0, autoAlpha: 1, duration: 0.4, clearProps: "all" },
    );
    return () => {
      tween.progress(1).kill();
    };
  }, [openSlot]);

  const apart = clientApart(draft);
  const theirForm = ours ? otherSlot(ours) : openSlot;
  const type = draft.case_type?.value ?? null;
  const typeStatus = draft.case_type?.status ?? "missing";
  const allegations = allegationsOf(draft);
  const fee = feeShown(draft);
  const advance = draft.advance_paise?.value ?? null;
  const advanceStatus = draft.advance_status;
  const paid =
    advanceStatus?.value === "paid" || advanceStatus?.value === "not_paid"
      ? advanceStatus.value
      : null;
  const hall = draft.court_hall?.value;
  const court = [draft.court_name?.value, hall && `Hall ${hall}`].filter(Boolean).join(", ");
  const contacts = draft.contacts ?? [];

  const listing: {
    label: string;
    name: string;
    target: EditTarget;
    field: Value<unknown> | undefined;
    text: string | null;
  }[] = [
    {
      label: "Case no.",
      name: "case number",
      target: "number",
      field: draft.case_number,
      text: draft.case_number?.value ?? null,
    },
    {
      label: "Court",
      name: "court",
      target: "court",
      field: draft.court_name,
      text: court || null,
    },
    {
      label: "Next date",
      name: "next date",
      target: "next",
      field: draft.next_date,
      text: draft.next_date?.value ? longDate(draft.next_date.value) : null,
    },
  ];
  // Two dates or two numbers were said: that needs an answer, so it isn't a thing to add later.
  const said = listing.filter((l) => l.text !== null || l.field?.status === "ambiguous");
  const later = listing.filter((l) => !said.includes(l));

  return (
    <div className="-mx-2 mt-6">
      <section aria-label="The parties">
        <div data-parties className="relative grid grid-cols-2 gap-1.5">
          {(["petitioner", "respondent"] as const).map((slot) => (
            <Tab
              key={slot}
              role={named[slot]}
              field={draft[slot] as Value<string> | undefined}
              ours={ours === null ? null : ours === slot}
              open={openSlot === slot}
              panelId={panelId}
              onOpen={() => setPicked(slot)}
            />
          ))}
          {/* The inner corner where the open tab runs into its folder, rounded like the rest. */}
          <span
            aria-hidden="true"
            className={cn(
              "pointer-events-none absolute bottom-0 size-2.5",
              openSlot === "petitioner" ? "left-[calc(50%-3px)]" : "right-[calc(50%-3px)]",
              ember ? "text-ember" : "text-sheet",
            )}
            style={{
              background: `radial-gradient(circle at ${
                openSlot === "petitioner" ? "100% 0" : "0 0"
              }, transparent 9.5px, currentColor 10px)`,
            }}
          />
          <span
            aria-hidden="true"
            data-vs
            className="pointer-events-none absolute top-2 left-1/2 grid size-9 -translate-x-1/2 place-items-center rounded-full bg-ground pb-0.5 font-serif text-[22px] leading-none italic"
          >
            v.
          </span>
        </div>
      </section>

      <section
        id={panelId}
        aria-label={ember ? "Our client" : openOurs === false ? "Opposing party" : named[openSlot]}
        className={cn(
          "rounded-b-[24px] px-5 pt-1 pb-3.5 transition-colors duration-300",
          openSlot === "petitioner" ? "rounded-tr-[24px]" : "rounded-tl-[24px]",
          ember ? "bg-ember text-on-ember" : "bg-sheet text-print",
        )}
      >
        <div ref={details} className="grid grid-cols-2 gap-x-4">
          {openOurs === null && side !== "other" && (
            <div className="col-span-2 flex flex-col items-start gap-2 py-3">
              <p className={heading}>Which side is ours?</p>
              <OneOf
                label="Which side is ours?"
                value={null}
                options={(["petitioner", "respondent"] as const).map((slot) => ({
                  value: slot,
                  label: named[slot],
                }))}
                onChange={(slot) => {
                  const criminal = named.petitioner === "Complainant";
                  onChange({
                    our_side: kept(
                      draft.our_side,
                      criminal ? (slot === "petitioner" ? "complainant" : "accused") : slot,
                    ),
                  });
                  setPicked(slot);
                }}
              />
            </div>
          )}
          {openOurs !== false && (
            <>
              {(apart !== null || openOurs === null) && (
                <Cell
                  label="Client"
                  field={draft.client_name}
                  text={draft.client_name?.value ?? null}
                  needed
                  wide
                  onEmber={ember}
                  onEdit={() => onEdit(ours ?? "client")}
                />
              )}
              <Cell
                label="Phone"
                name="client's phone"
                field={draft.client_phone}
                text={whole(draft.client_phone?.value)}
                needed
                onEmber={ember}
                onEdit={() => onEdit(ours ?? "client")}
              />
              <Cell
                label="Language"
                name="client's language"
                field={draft.client_language}
                text={
                  draft.client_language?.value
                    ? (LANGUAGE[draft.client_language.value] ?? draft.client_language.value)
                    : null
                }
                needed
                onEmber={ember}
                onEdit={() => onEdit(ours ?? "client")}
              />
            </>
          )}
          {ember && <Cell label="Advocate" field={{ status: "ok" }} text="You" onEmber />}
          {openOurs === false && (
            <Cell
              label="Phone"
              name="opposing party's phone"
              field={draft.opposite_party_phone}
              text={whole(draft.opposite_party_phone?.value)}
              onEdit={() => onEdit(openSlot)}
            />
          )}
          {(openOurs === false || (openOurs === null && draft.opposite_advocate?.value)) && (
            <>
              <Cell
                label={openOurs === null ? "Opposing advocate" : "Their advocate"}
                name="their advocate"
                field={draft.opposite_advocate}
                text={
                  draft.opposite_advocate?.value ? `Adv. ${draft.opposite_advocate.value}` : null
                }
                onEdit={() => onEdit(theirForm)}
              />
              <Cell
                label="Advocate's phone"
                name="their advocate's phone"
                field={draft.opposite_advocate_phone}
                text={whole(draft.opposite_advocate_phone?.value)}
                onEdit={() => onEdit(theirForm)}
              />
            </>
          )}
          <div className="col-start-2 flex items-end justify-end">
            <button
              type="button"
              aria-label={`Change the ${named[openSlot].toLowerCase()}`}
              onClick={() => onEdit(openSlot)}
              className="-mr-3 flex h-12 items-center gap-1.5 rounded-full px-3 text-[15px] font-semibold outline-none focus-visible:ring-2 focus-visible:ring-current active:bg-print/8"
            >
              <PenLine aria-hidden="true" className="size-4" strokeWidth={2} />
              Edit
            </button>
          </div>
        </div>
      </section>

      <div className="mt-3 rounded-[24px] bg-sheet px-5 text-print">
        <section aria-label="Case type" className={part}>
          <div className="relative flex min-h-12 items-center justify-between gap-4">
            <div className="min-w-0">
              <h2 className={heading}>
                {type && typeStatus !== "ok" ? (
                  <Heard status={typeStatus}>Case type</Heard>
                ) : (
                  "Case type"
                )}
              </h2>
              {typeStatus === "ambiguous" && draft.case_type?.note && (
                <p className="mt-1 text-[13px] leading-[1.35] font-medium opacity-75">
                  {draft.case_type.note}
                </p>
              )}
            </div>
            {type ? (
              <TypeStamp type={type} />
            ) : (
              <span className="shrink-0 text-[17px] font-medium">
                {typeStatus === "ambiguous" ? (
                  <Mark>unclear</Mark>
                ) : (
                  <span className="text-missing">Not heard</span>
                )}
              </span>
            )}
            <button
              type="button"
              aria-label={type ? "Change case type" : "Add case type"}
              onClick={() => onEdit("type")}
              className="absolute -inset-x-2 -inset-y-1 rounded-[12px] outline-none focus-visible:ring-2 focus-visible:ring-print active:bg-print/8"
            />
          </div>
          {said.length > 0 && (
            <div className="mt-2 grid grid-cols-2 gap-x-4">
              {said.map((l) => (
                <Cell
                  key={l.name}
                  label={l.label}
                  field={l.field}
                  text={l.text}
                  wide={l.target === "next" || said.length === 1}
                  onEdit={() => onEdit(l.target)}
                />
              ))}
            </div>
          )}
        </section>

        <section aria-label="Allegations" className={part}>
          <div className="flex items-center justify-between">
            <h2 className={heading}>
              {allegations.length > 0 ? (
                <Heard status={allegationsStatus(draft)}>Allegations</Heard>
              ) : (
                "Allegations"
              )}
            </h2>
            <Edit
              label={allegations.length ? "Change allegations" : "Add allegations"}
              onClick={() => onEdit("allegations")}
            />
          </div>
          {allegations.length > 0 ? (
            <ol className="mt-2.5 flex flex-col gap-1.5">
              {allegations.map((a, i) => (
                <li
                  // biome-ignore lint/suspicious/noArrayIndexKey: the same words can be said twice.
                  key={i}
                  className="flex items-baseline gap-3 text-[19px] leading-[1.4] tracking-[-0.01em]"
                >
                  <span aria-hidden="true" className="w-3 text-[14px] tabular-nums opacity-70">
                    {i + 1}
                  </span>
                  <span className="min-w-0 break-words">{sentence(a)}</span>
                </li>
              ))}
            </ol>
          ) : (
            <p className="mt-1 text-[17px] font-medium opacity-75">None said</p>
          )}
        </section>

        <section aria-label="Fees" className={part}>
          <div className="mb-1 flex items-center justify-between">
            <h2 className={heading}>Fees</h2>
            <Edit label="Change fees" onClick={() => onEdit("fees")} />
          </div>
          <Money
            label="Amount"
            name="fee amount"
            field={
              // A kind only read from the words keeps the amount under the highlighter too.
              fee.amount?.status === "ok" && draft.fee?.kind?.status === "inferred"
                ? { ...fee.amount, status: "inferred" }
                : fee.amount
            }
            under={
              fee.amount?.value == null
                ? null
                : [fee.per, fee.also && `${rupees(fee.also.paise)} ${fee.also.per}`]
                    .filter(Boolean)
                    .join(", ")
            }
            needed
            onEdit={() => onEdit("fees")}
          >
            <OneOf
              label="Fixed or variable fee"
              options={[
                { value: "fixed", label: "Fixed" },
                { value: "variable", label: "Variable" },
              ]}
              value={fee.way}
              onChange={(way) => onChange(feeWay(draft, way))}
            />
          </Money>
          <Money
            label="Advance"
            name="advance"
            field={draft.advance_paise}
            onEdit={() => onEdit("fees")}
          >
            {(advance !== null || paid !== null) && (
              <div className="flex flex-col items-end">
                <OneOf
                  label="Advance paid or not"
                  options={[
                    { value: "paid", label: "Paid" },
                    { value: "not_paid", label: "Not paid" },
                  ]}
                  value={paid}
                  onChange={(p) => onChange({ advance_status: kept(advanceStatus, p) })}
                />
                {(paid === null || advanceStatus?.status !== "ok") && (
                  <p className="mt-1.5 pr-2 text-[13px] leading-[1.35] font-medium">
                    <Mark>paid or not?</Mark>
                  </p>
                )}
              </div>
            )}
          </Money>
        </section>

        {contacts.length > 0 && (
          <section aria-label="Others on the case" className={part}>
            <h2 className={heading}>Others on the case</h2>
            <div className="mt-1 grid grid-cols-2 gap-x-4">
              {contacts.map((c, i) => (
                <Cell
                  // biome-ignore lint/suspicious/noArrayIndexKey: drafts have no ids; read-only list.
                  key={i}
                  label={sentence(c.relation?.value ?? c.role?.value ?? "contact")}
                  field={c.name}
                  text={[c.name?.value, whole(c.phone?.value)].filter(Boolean).join(" ") || null}
                  needed
                />
              ))}
            </div>
          </section>
        )}

        {later.length > 0 && (
          <section aria-label="Not said" className={cn(part, "py-2")}>
            <ul className="-mx-2 flex flex-wrap">
              {later.map((l) => (
                <li key={l.name}>
                  <button
                    type="button"
                    aria-label={`Add ${l.name}`}
                    onClick={() => onEdit(l.target)}
                    className="flex h-12 items-center gap-1 rounded-full px-2 text-[15px] font-medium outline-none focus-visible:ring-2 focus-visible:ring-print active:bg-print/8"
                  >
                    <Plus aria-hidden="true" className="size-4 opacity-60" strokeWidth={2} />
                    {l.label}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </div>
  );
}
