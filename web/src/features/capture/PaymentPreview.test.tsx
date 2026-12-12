import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { PaymentDraft } from "@/lib/api/client";
import { PaymentPreview } from "./DraftPreview";

// Fictional names only.
const record = vi.hoisted(() => ({
  mutate: vi.fn(),
  data: undefined as undefined | { receipt_no: number },
  isPending: false,
  isError: false,
  error: null,
}));
vi.mock("@/features/money/money", async (original) => ({
  ...(await original<typeof import("@/features/money/money")>()),
  useRecordPayment: () => record,
}));
const diaryCases = vi.hoisted(() => ({ list: [] as unknown[] }));
vi.mock("@/features/diary/diary", async (original) => ({
  ...(await original<typeof import("@/features/diary/diary")>()),
  useDiary: () => ({ data: { cases: diaryCases.list, tasks: [], demo: true } }),
}));

const frame = { onEditWords: vi.fn(), onClose: vi.fn(), onSpeakAgain: vi.fn() };
const ok = <T,>(value: T) => ({ value, status: "ok" as const });

const draft = (fields: Partial<PaymentDraft>): PaymentDraft =>
  ({
    transcript: "Murugan paid 2,000",
    client_name: ok("Murugan"),
    amount_paise: ok(200_000),
    occurred_on: { value: "2026-12-12", status: "inferred" },
    case_match: {
      status: "matched",
      case_id: "c-1",
      candidates: [
        { case_id: "c-1", title: "Murugan vs Selvi", case_number: "O.S. 12 of 2026", score: 1 },
      ],
    },
    ...fields,
  }) as PaymentDraft;

beforeEach(() => {
  record.mutate.mockClear();
  record.data = undefined;
  diaryCases.list = [];
});

describe("PaymentPreview, recording a payment", () => {
  it("waits for how it was paid when that wasn't heard: never guessed", () => {
    render(<PaymentPreview draft={draft({})} {...frame} />);
    const button = screen.getByRole("button", { name: "Pick how it was paid" });
    expect(button).toBeDisabled();
    fireEvent.click(screen.getByRole("radio", { name: "Cash" }));
    fireEvent.click(screen.getByRole("button", { name: "Record ₹2,000" }));
    expect(record.mutate).toHaveBeenCalledWith(
      expect.objectContaining({ case_id: "c-1", amount_paise: 200_000, method: "cash" }),
    );
  });

  it("asks which case when the words fit more than one", () => {
    render(
      <PaymentPreview
        draft={draft({
          method: ok("upi"),
          case_match: {
            status: "ambiguous",
            case_id: null,
            candidates: [
              {
                case_id: "c-1",
                title: "Murugan vs Selvi",
                case_number: "O.S. 12 of 2026",
                score: 1,
              },
              {
                case_id: "c-2",
                title: "Murugan vs Arul",
                case_number: "O.S. 40 of 2026",
                score: 1,
              },
            ],
          },
        })}
        {...frame}
      />,
    );
    expect(screen.getByRole("button", { name: "Pick the case to record it" })).toBeDisabled();
    fireEvent.click(screen.getByRole("radio", { name: /Murugan vs Arul/ }));
    fireEvent.click(screen.getByRole("button", { name: "Record ₹2,000" }));
    expect(record.mutate).toHaveBeenCalledWith(
      expect.objectContaining({ case_id: "c-2", method: "upi" }),
    );
  });

  it("takes a typed amount when none was heard", () => {
    render(
      <PaymentPreview
        draft={draft({ amount_paise: { value: null, status: "missing" }, method: ok("cash") })}
        {...frame}
      />,
    );
    fireEvent.change(screen.getByLabelText("Amount in rupees"), { target: { value: "1,500" } });
    fireEvent.click(screen.getByRole("button", { name: "Record ₹1,500" }));
    expect(record.mutate).toHaveBeenCalledWith(expect.objectContaining({ amount_paise: 150_000 }));
  });

  it("counts against an unpaid hearing only when the lawyer picks it", () => {
    const fee = { amountPaise: 150_000, paid: false, receiptNo: null };
    diaryCases.list = [{ id: "c-1", history: [{ id: "h-9", date: "2026-12-11", fee }] }];
    render(<PaymentPreview draft={draft({ method: ok("cash") })} {...frame} />);
    // Not linked unless chosen.
    expect(screen.getByRole("radio", { name: "Not for one hearing" })).toBeChecked();
    fireEvent.click(screen.getByRole("radio", { name: "₹1,500 for Friday, 11 December 2026" }));
    fireEvent.click(screen.getByRole("button", { name: "Record ₹2,000" }));
    expect(record.mutate).toHaveBeenCalledWith(
      expect.objectContaining({ case_id: "c-1", hearing_entry_id: "h-9" }),
    );
  });

  it("shows the receipt number once it is recorded", () => {
    record.data = { receipt_no: 4 };
    render(<PaymentPreview draft={draft({ method: ok("cash") })} {...frame} />);
    expect(screen.getByText("Recorded · receipt No. 4")).toBeInTheDocument();
  });
});
