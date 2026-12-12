import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { parseISO } from "date-fns";
import type { Diary, DiaryCase, HearingEntry } from "@/features/diary/diary";
import { api, type Schemas } from "@/lib/api/client";
import { ok, withSession } from "@/lib/api/session";

export type PaymentMethod = Schemas["PaymentMethod"];

/** How a payment came in, in the order lawyers are paid in district courts. */
export const METHODS: { value: PaymentMethod; label: string }[] = [
  { value: "cash", label: "Cash" },
  { value: "upi", label: "UPI" },
  { value: "bank", label: "Bank" },
  { value: "cheque", label: "Cheque" },
];

/** A key the phone makes when a money card opens: a retry with it is saved only once. */
export function newActionId(): string {
  return crypto.randomUUID();
}

/** A hearing whose appearance fee is charged and not yet paid. */
export interface UnpaidAppearance {
  case: DiaryCase;
  hearing: HearingEntry & { fee: NonNullable<HearingEntry["fee"]> };
}

/**
 * Every unpaid appearance fee in the diary, oldest first: what to collect. Only for clients
 * who still owe: a payment not tied to a hearing that settles the balance ends the reminders.
 */
export function unpaidAppearances(diary: Diary): UnpaidAppearance[] {
  return diary.cases
    .filter((c) => c.balancePaise > 0)
    .flatMap((c) =>
      c.history.flatMap((h) =>
        h.fee && !h.fee.paid ? [{ case: c, hearing: { ...h, fee: h.fee } }] : [],
      ),
    )
    .sort((a, b) => parseISO(a.hearing.date).getTime() - parseISO(b.hearing.date).getTime());
}

const reload = (client: ReturnType<typeof useQueryClient>) =>
  client.invalidateQueries({ queryKey: ["diary"] });

/** "Yes, paid": record what is still owed on this hearing's fee. Asking twice records once. */
export function usePayHearing() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (v: { hearingId: string; method: PaymentMethod; actionId: string }) =>
      ok(
        await withSession(() =>
          api.POST("/api/hearings/{hearing_id}/payment", {
            params: { path: { hearing_id: v.hearingId } },
            body: { method: v.method, action_id: v.actionId },
          }),
        ),
        "record the payment",
      ),
    onSuccess: () => reload(client),
  });
}

/** The polite reminder for a hearing's unpaid fee, in one language. Never sent by us. */
export function useFeeReminder(hearingId: string | null, language: Schemas["Language"]) {
  return useQuery({
    queryKey: ["fee-reminder", hearingId, language],
    enabled: hearingId !== null,
    staleTime: Number.POSITIVE_INFINITY,
    retry: 1,
    queryFn: async () =>
      ok(
        await withSession(() =>
          api.POST("/api/hearings/{hearing_id}/fee-reminder", {
            params: { path: { hearing_id: hearingId ?? "" } },
            body: { language },
          }),
        ),
        "draft the reminder",
      ),
  });
}

/** The payment card's save: a payment against one case, with the next receipt number. */
export function useRecordPayment() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: Schemas["PaymentCreate"]) =>
      ok(await withSession(() => api.POST("/api/payments", { body })), "record the payment"),
    onSuccess: () => reload(client),
  });
}

/** Agree a new fee for a case. Fees already charged keep their amount. */
export function useSetFee() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (v: { caseId: string; fee: Schemas["FeeAgreementIn"] }) =>
      ok(
        await withSession(() =>
          api.PUT("/api/cases/{case_id}/fee", {
            params: { path: { case_id: v.caseId } },
            body: v.fee,
          }),
        ),
        "save the fee",
      ),
    onSuccess: () => reload(client),
  });
}

/** Add a task to a case by hand. */
export function useAddTask() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: Schemas["TaskCreate"]) =>
      ok(await withSession(() => api.POST("/api/tasks", { body })), "add the task"),
    onSuccess: () => reload(client),
  });
}

/** Whole rupees as typed ("1,500" or "1500") to paise; null when it isn't an amount. */
export function paiseFromText(text: string): number | null {
  const digits = text.replace(/[,\s₹]/g, "");
  if (!/^\d{1,8}$/.test(digits)) return null;
  const n = Number(digits);
  return n > 0 ? n * 100 : null;
}
