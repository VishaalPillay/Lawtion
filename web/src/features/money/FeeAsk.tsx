import { CircleCheck } from "lucide-react";
import { useState } from "react";
import { FrostedPill, PrimaryButton, SecondaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import { rupees } from "@/features/capture/intent";
import { longDate } from "@/features/confirm/draft";
import type { MessageLanguage } from "@/features/messages/compose";
import { METHODS, newActionId, type PaymentMethod, usePayHearing } from "./money";
import { ReminderMessage } from "./ReminderMessage";

/**
 * Straight after a hearing is saved with its appearance fee: "Did Murugan pay the ₹1,500?"
 * Yes records the payment (with a receipt number); Not yet opens the polite reminder to share.
 * Either way, or Later, the lawyer goes on to the client update.
 */
export function FeeAsk({
  hearingId,
  hearingDate,
  amountPaise,
  client,
  onDone,
}: {
  hearingId: string;
  hearingDate: string;
  amountPaise: number;
  client: { name: string; phone: string; language: MessageLanguage } | null;
  /** On to the client update. */
  onDone: () => void;
}) {
  const [method, setMethod] = useState<PaymentMethod>("cash");
  const [asked, setAsked] = useState<"ask" | "remind">("ask");
  const [actionId] = useState(newActionId);
  const pay = usePayHearing();
  const first = client?.name.split(" ")[0];
  const amount = rupees(amountPaise);

  if (pay.data) {
    return (
      <Screen onDone={onDone} doneLabel="Next">
        <p className="mt-5 flex items-center gap-2 text-[17px] font-medium text-positive">
          <CircleCheck aria-hidden="true" className="size-5" />
          Paid · receipt No. {pay.data.receipt_no}
        </p>
        <h1 className="mt-3 text-[34px] leading-[1.1] font-display tracking-[-0.01em]">
          {amount} received{first ? ` from ${first}` : ""}
        </h1>
        <div className="mt-auto pt-8">
          <PrimaryButton onClick={onDone}>
            {first ? `Next: tell ${first}` : "Next: the client update"}
          </PrimaryButton>
        </div>
      </Screen>
    );
  }

  if (asked === "remind") {
    return (
      <Screen onDone={onDone} doneLabel="Next">
        <h1 className="mt-5 text-[34px] leading-[1.1] font-display tracking-[-0.01em]">
          Remind {first ?? "your client"}
        </h1>
        <div className="mt-5">
          <ReminderMessage
            hearingId={hearingId}
            phone={client?.phone || null}
            language={client?.language ?? "ta"}
          />
        </div>
        <div className="mt-auto pt-6">
          <SecondaryButton onClick={onDone}>
            {first ? `Next: tell ${first} about the hearing` : "Next: the client update"}
          </SecondaryButton>
        </div>
      </Screen>
    );
  }

  return (
    <Screen onDone={onDone} doneLabel="Later">
      <h1 className="mt-5 text-[34px] leading-[1.1] font-display tracking-[-0.01em]">
        Did {first ?? "the client"} <em className="font-serif font-normal">pay</em>?
      </h1>
      {/* The one focal thing: the amount this appearance added to the bill. */}
      <div className="mt-6 rounded-[28px] bg-surface p-6">
        <p className="text-[64px] leading-[0.9] font-display tracking-[-0.02em]">{amount}</p>
        <p className="mt-3 text-[15px] leading-[1.45] font-medium text-ink-dim">
          For {longDate(hearingDate)}
        </p>
      </div>
      <div className="mt-6">
        <p className="mb-2 text-[15px] font-medium text-ink-dim">Paid by</p>
        <Segmented label="Paid by" options={METHODS} value={method} onChange={setMethod} />
      </div>
      <div className="mt-auto flex flex-col gap-3 pt-8">
        {pay.isError && (
          <p role="alert" className="text-[15px] leading-[1.45] font-medium text-danger">
            {pay.error.message}. Nothing was recorded.
          </p>
        )}
        <PrimaryButton
          disabled={pay.isPending}
          onClick={() => pay.mutate({ hearingId, method, actionId })}
        >
          {pay.isPending ? "Recording…" : `Yes, ${amount} paid`}
        </PrimaryButton>
        <SecondaryButton onClick={() => setAsked("remind")}>Not yet</SecondaryButton>
      </div>
    </Screen>
  );
}

function Screen({
  onDone,
  doneLabel,
  children,
}: {
  onDone: () => void;
  doneLabel: string;
  children: React.ReactNode;
}) {
  return (
    <main className="mx-auto flex min-h-svh max-w-md flex-col px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+24px)]">
      <header className="flex min-h-11 items-center justify-between gap-4">
        <span className="flex items-center gap-1.5 text-[15px] font-medium text-positive">
          <CircleCheck aria-hidden="true" className="size-[18px]" />
          Saved to the diary
        </span>
        <FrostedPill onClick={onDone} className="border-line">
          {doneLabel}
        </FrostedPill>
      </header>
      {children}
    </main>
  );
}
