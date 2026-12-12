import { CircleAlert, CircleHelp, PenLine, Plus } from "lucide-react";
import { Fragment, type ReactNode, useLayoutEffect, useRef, useState } from "react";
import { longDate } from "@/features/confirm/draft";
import type { FieldStatus } from "@/lib/api/client";
import { cn } from "@/lib/utils";
import {
  type EditTarget,
  type IntakeDraft,
  ourSlot,
  phoneText,
  roles,
  type Value,
} from "./intakeEdits";
import { rupees } from "./intent";

const CASE_TYPE: Record<string, string> = {
  civil: "Civil",
  criminal: "Criminal",
  family: "Family",
};
const LANGUAGE: Record<string, string> = { en: "English", ta: "Tamil", hi: "Hindi" };
const ADVANCE: Record<string, string> = {
  paid: "paid",
  not_paid: "not paid yet",
  not_said: "paid or not?",
};

/** A word on a fact that needs the lawyer: red when it wasn't heard, amber to check. */
function Flag({
  status,
  children,
  onEmber = false,
}: {
  status: FieldStatus;
  children?: ReactNode;
  /** On the ember tile the flag is black: red or amber would not read there. */
  onEmber?: boolean;
}) {
  if (status === "ok") return null;
  const red = status === "missing";
  const Icon = red ? CircleAlert : CircleHelp;
  return (
    <span
      className={cn(
        "inline-flex items-baseline gap-1 text-[15px] font-medium whitespace-nowrap",
        onEmber ? "text-on-ember" : red ? "text-danger" : "text-caution",
      )}
    >
      <Icon
        aria-hidden="true"
        className="size-3.5 translate-y-[2px] self-start"
        strokeWidth={2.2}
      />
      {children ?? (red ? "not heard" : status === "inferred" ? "check" : "unclear")}
    </span>
  );
}

/** One fact on a line: its words, or a red flag naming it when it wasn't heard. */
interface Piece {
  /** What it is, for the flag when missing ("phone") and the "not said" line. */
  name: string;
  field: Value<unknown> | undefined;
  text: string | null;
  /** Normal to be missing: then it only joins the quiet "not said" line. */
  optional?: boolean;
}

const statusOf = (p: Piece): FieldStatus => p.field?.status ?? "missing";

/** A phone number never breaks across lines: "+91 98410 55555" stays whole. */
const whole = (e164: string | null | undefined) => phoneText(e164)?.replace(/ /g, "\u00a0") ?? null;

/** A whole party or line, tapped to change it: a quiet pen says so, the row lights a touch. */
function Tap({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      className="absolute -inset-x-3 inset-y-0 rounded-[14px] transition-colors duration-200 outline-none focus-visible:ring-2 focus-visible:ring-ember active:bg-ink/5"
    />
  );
}

const Pen = () => (
  <PenLine aria-hidden="true" className="size-4 shrink-0 text-ink-faint" strokeWidth={1.8} />
);

/**
 * A line of facts under a small label: "Civil · Rent recovery". A fact to check carries its
 * flag right after it; a needed fact that wasn't heard becomes "phone not heard" in red. An
 * optional one that wasn't said is left off here (it goes to the last line).
 */
function Facts({ label, pieces, onEdit }: { label: string; pieces: Piece[]; onEdit: () => void }) {
  const shown = pieces.filter((p) => p.text !== null || !p.optional);
  if (shown.length === 0) return null;
  const notes = shown.map((p) => p.field?.note).filter(Boolean);
  return (
    <section aria-label={label} className="relative grid grid-cols-[84px_1fr_auto] gap-x-3 py-3.5">
      <Tap label={`Change ${label.toLowerCase()}`} onClick={onEdit} />
      <h3 className="pt-[5px] text-[13px] leading-[1.3] font-medium text-ink-dim">{label}</h3>
      <div className="min-w-0">
        <p className="text-[20px] leading-[1.35] font-light tracking-[-0.01em] break-words">
          {shown.map((p, i) => (
            <Fragment key={p.name}>
              {i > 0 && <span className="text-ink-faint"> · </span>}
              {p.text !== null ? (
                <>
                  {p.text}
                  {statusOf(p) !== "ok" && (
                    <>
                      {" "}
                      <Flag status={statusOf(p)} />
                    </>
                  )}
                </>
              ) : (
                <Flag status="missing">{p.name} not heard</Flag>
              )}
            </Fragment>
          ))}
        </p>
        {notes.map((n) => (
          <p key={n} className="mt-1 text-[14px] leading-[1.4] font-medium text-ink-dim">
            {n}
          </p>
        ))}
      </div>
      <span className="pt-[7px]">
        <Pen />
      </span>
    </section>
  );
}

/**
 * A name as large as its tile allows: it starts at 34px and steps down until its longest
 * word fits, so "Ramalingam" or கண்ணன் never splits mid-word. Words still wrap at spaces.
 */
function FitName({ name, className }: { name: string; className: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [size, setSize] = useState(34);
  // biome-ignore lint/correctness/useExhaustiveDependencies: refit when the name changes.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || el.clientWidth === 0) return; // not laid out (tests)
    let px = 34;
    el.style.fontSize = `${px}px`;
    while (px > 18 && el.scrollWidth > el.clientWidth + 1) {
      px -= 1;
      el.style.fontSize = `${px}px`;
    }
    setSize(px);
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
 * One side of the face-off, a whole tile to tap. Our client's tile is filled ember; the
 * opposing party's is an outline. When the side we act for wasn't heard, both are outlines.
 */
function Party({
  role,
  field,
  ours,
  onEdit,
}: {
  role: string;
  field: Value<string> | undefined;
  ours: boolean | null;
  onEdit: () => void;
}) {
  const name = field?.value ?? null;
  const status = field?.status ?? "missing";
  const filled = ours === true;
  return (
    <button
      type="button"
      data-tile
      aria-label={`Change the ${role.toLowerCase()}`}
      onClick={onEdit}
      className={cn(
        "flex min-h-[200px] min-w-0 flex-col rounded-[28px] px-4 pt-[18px] pb-5 text-left transition-transform duration-200 outline-none focus-visible:ring-2 focus-visible:ring-ink active:scale-[0.98]",
        filled ? "bg-ember text-on-ember" : "border border-line text-ink",
      )}
    >
      <span className={cn("text-[14px] leading-none font-semibold", !filled && "text-ink-dim")}>
        {ours === true ? "Our client" : ours === false ? "Opposing party" : role}
      </span>
      {name ? (
        <FitName
          name={name}
          className={cn(
            "mt-auto pt-6 leading-[1.05] tracking-[-0.04em]",
            filled ? "font-light" : "font-extralight",
          )}
        />
      ) : (
        <span
          className={cn(
            "mt-auto block pt-6 text-[28px] leading-[1.05] font-extralight tracking-[-0.04em]",
            filled ? "opacity-60" : "text-ink-faint",
          )}
        >
          Not heard
        </span>
      )}
      {ours !== null && (
        <span
          className={cn(
            "mt-1.5 text-[14px] leading-[1.3] font-medium",
            filled ? "opacity-70" : "text-ink-dim",
          )}
        >
          {role}
        </span>
      )}
      {status !== "ok" && (
        <span className="mt-2">
          <Flag status={status} onEmber={filled}>
            {name ? undefined : "name not heard"}
          </Flag>
        </span>
      )}
      {field?.note && (
        <span
          className={cn(
            "mt-1 text-[13px] leading-[1.35] font-medium",
            filled ? "opacity-70" : "text-ink-dim",
          )}
        >
          {field.note}
        </span>
      )}
    </button>
  );
}

/**
 * The new case, read back clean: the two parties face off side by side, our client's tile in
 * ember, the opposing party's in outline, a serif "v." on the seam. Then the rest as short
 * lines of facts. Nothing is guessed: a needed fact not heard
 * says so in red where it would be, and what is fine to leave for later (case number, court,
 * next date…) is gathered at the end, each a tap away.
 */
export function IntakeSummary({
  draft,
  onEdit,
}: {
  draft: IntakeDraft;
  /** A party or a line was tapped: open its sheet. */
  onEdit: (target: EditTarget) => void;
}) {
  const side = draft.our_side?.value;
  const ours = ourSlot(side);
  const named = roles(side, draft.case_type?.value);
  const fee = draft.fee;
  const kind = fee?.kind?.value;
  const each = fee?.appearance_fee_paise?.value;
  const total = fee?.total_paise?.value;
  const ourName = ours ? draft[ours]?.value : null;
  const sameName =
    !!ourName &&
    ourName.trim().toLowerCase() === (draft.client_name?.value ?? "").trim().toLowerCase();
  const advance = draft.advance_paise?.value;

  const lines: { label: string; target: EditTarget; pieces: Piece[] }[] = [
    {
      label: "Client",
      target: "client",
      pieces: [
        ...(sameName
          ? []
          : [{ name: "name", field: draft.client_name, text: draft.client_name?.value ?? null }]),
        { name: "phone", field: draft.client_phone, text: whole(draft.client_phone?.value) },
        {
          name: "language",
          field: draft.client_language,
          text: draft.client_language?.value
            ? `Messages in ${LANGUAGE[draft.client_language.value] ?? draft.client_language.value}`
            : null,
        },
      ],
    },
    {
      label: "Opposing party",
      target: "opposing",
      pieces: [
        {
          name: "their advocate",
          field: draft.opposite_advocate,
          text: draft.opposite_advocate?.value ? `Adv. ${draft.opposite_advocate.value}` : null,
          optional: true,
        },
        {
          name: "their advocate's phone",
          field: draft.opposite_advocate_phone,
          text: whole(draft.opposite_advocate_phone?.value),
          optional: true,
        },
      ],
    },
    {
      label: "Case",
      target: "case",
      pieces: [
        {
          name: "case type",
          field: draft.case_type,
          text: draft.case_type?.value
            ? (CASE_TYPE[draft.case_type.value] ?? draft.case_type.value)
            : null,
        },
        {
          name: "matter",
          field: draft.category,
          text: draft.category?.value ?? null,
          optional: true,
        },
        {
          name: "case number",
          field: draft.case_number,
          text: draft.case_number?.value ? `No. ${draft.case_number.value}` : null,
          optional: true,
        },
      ],
    },
    {
      label: "Court",
      target: "court",
      pieces: [
        {
          name: "court",
          field: draft.court_name,
          text:
            [draft.court_name?.value, draft.court_hall?.value && `Hall ${draft.court_hall.value}`]
              .filter(Boolean)
              .join(", ") || null,
          optional: true,
        },
      ],
    },
    {
      label: "Next date",
      target: "next",
      pieces: [
        {
          name: "next date",
          field: draft.next_date,
          text: draft.next_date?.value ? longDate(draft.next_date.value) : null,
          optional: true,
        },
      ],
    },
    {
      label: "Fees",
      target: "fees",
      pieces: [
        {
          name: "fee",
          field: kind === "per_appearance" && each != null ? fee?.appearance_fee_paise : fee?.kind,
          text:
            kind === "per_appearance"
              ? each != null
                ? `${rupees(each)} a hearing`
                : "Per hearing"
              : kind === "fixed"
                ? "Fixed fee"
                : kind === "per_stage"
                  ? "By stage"
                  : null,
        },
        ...(kind === "per_appearance" && each != null && fee?.kind?.status !== "ok"
          ? [{ name: "fee kind", field: fee?.kind, text: "per hearing?" }]
          : []),
        ...(kind !== "per_appearance" && each != null
          ? [
              {
                name: "each hearing",
                field: fee?.appearance_fee_paise,
                text: `${rupees(each)} a hearing`,
              },
            ]
          : []),
        {
          name: "total",
          field: fee?.total_paise,
          text: total != null ? `${rupees(total)} in all` : null,
          optional: true,
        },
        {
          name: "advance",
          field: draft.advance_status?.status !== "ok" ? draft.advance_status : draft.advance_paise,
          text:
            advance != null
              ? `${rupees(advance)} advance${
                  draft.advance_status?.value ? `, ${ADVANCE[draft.advance_status.value]}` : ""
                }`
              : null,
          optional: true,
        },
      ],
    },
  ];

  const notSaid = lines.flatMap((l) =>
    l.pieces.filter((p) => p.optional && p.text === null).map((p) => ({ ...p, target: l.target })),
  );

  return (
    <div className="mt-8">
      <section aria-label="The parties">
        <div data-parties className="relative grid grid-cols-2 gap-2.5">
          <Party
            role={named.petitioner}
            field={draft.petitioner as Value<string> | undefined}
            ours={ours === null ? null : ours === "petitioner"}
            onEdit={() => onEdit("petitioner")}
          />
          <Party
            role={named.respondent}
            field={draft.respondent as Value<string> | undefined}
            ours={ours === null ? null : ours === "respondent"}
            onEdit={() => onEdit("respondent")}
          />
          <span
            aria-hidden="true"
            data-vs
            className="pointer-events-none absolute top-1/2 left-1/2 grid size-11 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-ground pb-0.5 font-serif text-[26px] leading-none italic"
          >
            v.
          </span>
        </div>
        {ours === null && side !== "other" ? (
          <button
            type="button"
            onClick={() => onEdit("petitioner")}
            className="mx-auto mt-1 flex min-h-12 items-center rounded-[14px] px-3 active:bg-ink/5"
          >
            <Flag status="missing">which side is ours? not heard</Flag>
          </button>
        ) : null}
      </section>

      <div className="mt-6 divide-y divide-line border-t border-line">
        {lines.map((l) => (
          <Facts key={l.label} label={l.label} pieces={l.pieces} onEdit={() => onEdit(l.target)} />
        ))}
      </div>

      {notSaid.length > 0 && (
        <section aria-label="Not said" className="mt-6">
          <h3 className="text-[14px] leading-[1.45] font-medium text-ink-faint">
            Not said, fill in later
          </h3>
          <ul className="mt-3 flex flex-wrap gap-2">
            {notSaid.map((p) => (
              <li key={p.name}>
                <button
                  type="button"
                  aria-label={`Add ${p.name}`}
                  onClick={() => onEdit(p.target)}
                  className="flex h-11 items-center gap-1.5 rounded-full border border-line pr-4 pl-3 text-[15px] font-medium text-ink-dim transition-colors active:bg-ink/5"
                >
                  <Plus aria-hidden="true" className="size-4 text-ember" strokeWidth={2.2} />
                  {p.name}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
