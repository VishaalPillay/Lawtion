import { CircleCheck } from "lucide-react";
import { useEffect, useId, useState } from "react";
import { PrimaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import { Sheet } from "@/components/ui/Sheet";
import { rupees } from "@/features/capture/intent";
import { longDate } from "@/features/confirm/draft";
import type { CaseFee, DiaryCase, HearingEntry } from "@/features/diary/diary";
import { cn } from "@/lib/utils";
import {
  METHODS,
  newActionId,
  type PaymentMethod,
  paiseFromText,
  usePayHearing,
  useRecordPayment,
  useSetFee,
} from "./money";
import { ReminderMessage } from "./ReminderMessage";

type Open =
  | { kind: "fee" }
  | { kind: "payment" }
  | { kind: "paid"; hearing: HearingEntry }
  | { kind: "remind"; hearing: HearingEntry };

const pill =
  "flex h-11 items-center rounded-full border border-line bg-pill px-4 text-[15px] font-medium text-ink transition-transform duration-300 ease-spring active:scale-96";

const TOTAL = { fixed: "fixed fee", per_stage: "in stages" } as const;

/** "₹1,500 each hearing", "₹15,000 fixed fee": the fee agreed. "" when no amount is yet. */
export function feeText(fee: CaseFee | null): string {
  if (!fee) return "";
  const each = fee.eachPaise ? `${rupees(fee.eachPaise)} each hearing` : "";
  if (fee.kind === "per_appearance" || !fee.totalPaise) return each;
  const way = fee.kind ? TOTAL[fee.kind] : "in all";
  return `${rupees(fee.totalPaise)} ${way}`;
}

/** What else was said about the fee: a second amount, or that its kind is still to be set. */
export function feeNote(fee: CaseFee | null): string | undefined {
  if (!fee || !feeText(fee)) return undefined;
  const second =
    !fee.eachPaise || !fee.totalPaise
      ? ""
      : fee.kind === "per_appearance"
        ? `Also ${rupees(fee.totalPaise)} in all`
        : `Also ${rupees(fee.eachPaise)} each hearing`;
  return [second, fee.kind ? "" : "Fixed or each hearing? Not set yet"].filter(Boolean).join(". ");
}

/**
 * The case's money on its page: what the client owes, the fee, each unpaid appearance with
 * Paid and Remind, and the payments received. Every change is the lawyer's tap.
 */
export function CaseMoney({
  c,
  remind,
  onRemindShown,
}: {
  c: DiaryCase;
  remind?: string;
  onRemindShown?: () => void;
}) {
  const [open, setOpen] = useState<Open | null>(null);
  // Opened from the 7 pm push: straight to that hearing's reminder, if it's still unpaid.
  useEffect(() => {
    if (!remind) return;
    const hearing = c.history.find((h) => h.id === remind && h.fee && !h.fee.paid);
    if (hearing) setOpen({ kind: "remind", hearing });
    onRemindShown?.();
  }, [remind, c.history, onRemindShown]);
  const close = () => setOpen(null);
  const balance = c.balancePaise;
  // Settled overall (say, one payment for several hearings): nothing left to chase.
  const unpaid = balance > 0 ? c.history.filter((h) => h.fee && !h.fee.paid) : [];
  const payments = c.money.filter((m) => m.kind === "payment");
  const first = c.clientName.split(" ")[0] || "The client";

  const title: Record<Open["kind"], string> = {
    fee: "The fee",
    payment: "Record a payment",
    paid: "Mark it paid",
    remind: `Remind ${first}`,
  };

  return (
    <section aria-label="Fees">
      <h2 className="mb-2 flex min-h-12 items-center font-display text-[21px] leading-[1.2]">
        Fees
      </h2>
      <div className="pt-1">
        {feeText(c.fee) || c.money.length > 0 ? (
          <>
            <p className="text-[48px] leading-[0.95] font-display tracking-[-0.02em]">
              {balance > 0
                ? rupees(balance)
                : balance < 0
                  ? rupees(-balance)
                  : c.billedPaise > 0
                    ? "All paid"
                    : "Nothing yet"}
            </p>
            <p className="mt-2 text-[15px] leading-[1.45] font-medium text-ink-dim">
              {balance > 0
                ? `${first} owes`
                : balance < 0
                  ? `${first} has paid ahead`
                  : c.billedPaise > 0
                    ? `Billed ${rupees(c.billedPaise)}`
                    : c.fee?.kind === "per_appearance"
                      ? "Each hearing you appear at adds its fee"
                      : "Nothing billed yet"}
            </p>
          </>
        ) : (
          <p className="text-[21px] leading-[1.3] font-display">No fee set</p>
        )}
        <div className="mt-5 flex flex-wrap gap-2.5">
          <button type="button" onClick={() => setOpen({ kind: "fee" })} className={pill}>
            {feeText(c.fee) || "Set the fee"}
          </button>
          <button type="button" onClick={() => setOpen({ kind: "payment" })} className={pill}>
            Record a payment
          </button>
        </div>
      </div>

      {unpaid.length > 0 && (
        <ul className="mt-5 border-b border-line">
          {unpaid.map((h) => (
            <li key={h.id} className="flex min-h-16 items-center gap-3 border-t border-line py-3">
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="text-lg font-medium">{rupees(h.fee?.amountPaise ?? 0)} due</span>
                <span className="text-[15px] leading-[1.45] font-medium text-ink-dim">
                  {longDate(h.date)}
                </span>
              </span>
              <button
                type="button"
                onClick={() => setOpen({ kind: "remind", hearing: h })}
                className={pill}
              >
                Remind
              </button>
              <button
                type="button"
                onClick={() => setOpen({ kind: "paid", hearing: h })}
                className={cn(pill, "border-ember bg-ember text-on-ember")}
              >
                Paid
              </button>
            </li>
          ))}
        </ul>
      )}

      {payments.length > 0 && (
        <ul className="mt-5 border-b border-line">
          {payments.slice(0, 5).map((p) => (
            <li key={p.id} className="flex min-h-14 items-center gap-3 border-t border-line py-2.5">
              <CircleCheck aria-hidden="true" className="size-4 shrink-0 text-positive" />
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="text-[17px] font-medium">
                  {rupees(-p.amountPaise)} received
                  {p.note === "Advance" ? " · advance" : ""}
                </span>
                <span className="text-[15px] font-medium text-ink-dim">
                  {[
                    longDate(p.date),
                    METHODS.find((m) => m.value === p.method)?.label,
                    p.receiptNo && `receipt No. ${p.receiptNo}`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}

      <Sheet open={open !== null} title={open ? title[open.kind] : ""} onClose={close}>
        {open?.kind === "fee" && <FeeForm c={c} onDone={close} />}
        {open?.kind === "payment" && <PaymentForm caseId={c.id} onDone={close} />}
        {open?.kind === "paid" && <PaidForm hearing={open.hearing} onDone={close} />}
        {open?.kind === "remind" && (
          <div className="pt-3">
            <ReminderMessage
              hearingId={open.hearing.id}
              phone={c.clientPhone || null}
              language={c.clientLanguage}
            />
          </div>
        )}
      </Sheet>
    </section>
  );
}

const FEE_KINDS: { value: NonNullable<CaseFee["kind"]>; label: string }[] = [
  { value: "per_appearance", label: "Each hearing" },
  { value: "fixed", label: "Fixed" },
  { value: "per_stage", label: "By stage" },
];

export function RupeesField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
}) {
  const id = useId();
  return (
    <div className="mt-5">
      <label htmlFor={id} className="mb-2 block text-[15px] font-medium text-ink-dim">
        {label}
      </label>
      <div className="relative">
        <span
          aria-hidden="true"
          className="pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-[17px] text-ink-dim"
        >
          ₹
        </span>
        <input
          id={id}
          inputMode="numeric"
          value={value}
          onChange={(e) => onChange(e.target.value.replace(/[^\d,]/g, "").slice(0, 10))}
          className="h-14 w-full rounded-[16px] border border-line bg-ground pr-4 pl-9 text-[19px] outline-none focus:border-ink"
        />
      </div>
    </div>
  );
}

/** Agree the fee, or a new one: fees already charged keep their amount. */
export function FeeForm({ c, onDone }: { c: DiaryCase; onDone: () => void }) {
  const fee = c.fee;
  // An amount whose kind wasn't said opens with none picked: it is the lawyer's to say.
  const [kind, setKind] = useState<CaseFee["kind"]>(
    fee && feeText(fee) ? fee.kind : "per_appearance",
  );
  const start = kind === "per_appearance" ? fee?.eachPaise : (fee?.totalPaise ?? fee?.eachPaise);
  const [text, setText] = useState(start ? String(start / 100) : "");
  const save = useSetFee();
  const paise = paiseFromText(text);
  return (
    <div className="pt-3">
      <Segmented label="Fee" options={FEE_KINDS} value={kind} onChange={setKind} />
      <RupeesField
        label={
          kind === null
            ? "Amount"
            : kind === "per_appearance"
              ? "For each hearing"
              : "For the whole case"
        }
        value={text}
        onChange={setText}
      />
      {save.isError && (
        <p role="alert" className="mt-4 text-[15px] font-medium text-danger">
          {save.error.message}. Nothing was changed.
        </p>
      )}
      <div className="mt-7">
        <PrimaryButton
          disabled={paise === null || kind === null || save.isPending}
          onClick={() =>
            paise !== null &&
            kind !== null &&
            save.mutate(
              {
                caseId: c.id,
                fee:
                  kind === "per_appearance"
                    ? { kind, appearance_fee_paise: paise, total_paise: null }
                    : { kind, appearance_fee_paise: null, total_paise: paise },
              },
              { onSuccess: onDone },
            )
          }
        >
          {save.isPending ? "Saving…" : kind ? "Save the fee" : "Pick how it is charged"}
        </PrimaryButton>
      </div>
    </div>
  );
}

function MethodChoice({
  value,
  onChange,
}: {
  value: PaymentMethod | null;
  onChange: (m: PaymentMethod) => void;
}) {
  return (
    <div className="mt-5">
      <p className="mb-2 text-[15px] font-medium text-ink-dim">Paid by</p>
      <Segmented label="Paid by" options={METHODS} value={value} onChange={onChange} />
    </div>
  );
}

/** "Yes, paid" for one appearance, from the case page. */
function PaidForm({ hearing, onDone }: { hearing: HearingEntry; onDone: () => void }) {
  const [method, setMethod] = useState<PaymentMethod | null>(null);
  const [actionId] = useState(newActionId);
  const pay = usePayHearing();
  const amount = rupees(hearing.fee?.amountPaise ?? 0);
  return (
    <div className="pt-1">
      <p className="text-[17px] leading-[1.45]">
        {amount} for {longDate(hearing.date)}
      </p>
      <MethodChoice value={method} onChange={setMethod} />
      {pay.isError && (
        <p role="alert" className="mt-4 text-[15px] font-medium text-danger">
          {pay.error.message}. Nothing was recorded.
        </p>
      )}
      <div className="mt-7">
        <PrimaryButton
          disabled={method === null || pay.isPending}
          onClick={() =>
            method && pay.mutate({ hearingId: hearing.id, method, actionId }, { onSuccess: onDone })
          }
        >
          {pay.isPending ? "Recording…" : method ? `Record ${amount}` : "Pick how it was paid"}
        </PrimaryButton>
      </div>
    </div>
  );
}

/** Any other payment for the case: an advance, part of a fixed fee. */
function PaymentForm({ caseId, onDone }: { caseId: string; onDone: () => void }) {
  const [text, setText] = useState("");
  const [method, setMethod] = useState<PaymentMethod | null>(null);
  const [actionId] = useState(newActionId);
  const record = useRecordPayment();
  const paise = paiseFromText(text);
  return (
    <div className="pt-1">
      <RupeesField label="Amount" value={text} onChange={setText} />
      <MethodChoice value={method} onChange={setMethod} />
      {record.isError && (
        <p role="alert" className="mt-4 text-[15px] font-medium text-danger">
          {record.error.message}. Nothing was saved.
        </p>
      )}
      <div className="mt-7">
        <PrimaryButton
          disabled={paise === null || method === null || record.isPending}
          onClick={() =>
            paise !== null &&
            method &&
            record.mutate(
              {
                case_id: caseId,
                amount_paise: paise,
                method,
                occurred_on: null,
                note: null,
                hearing_entry_id: null,
                action_id: actionId,
              },
              { onSuccess: onDone },
            )
          }
        >
          {record.isPending ? "Recording…" : paise ? `Record ${rupees(paise)}` : "Record it"}
        </PrimaryButton>
      </div>
    </div>
  );
}
