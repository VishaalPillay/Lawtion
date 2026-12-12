import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render as rtlRender, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { feeToFile, toNewCase } from "@/features/capture/intakeEdits";
import { caseFromApi, type Diary, demoDiary, NO_MONEY } from "@/features/diary/diary";
import type { Schemas } from "@/lib/api/client";
import { FeeAsk } from "./FeeAsk";
import { paiseFromText, unpaidAppearances } from "./money";

// Fictional data only. The server answers "yes, paid" and the reminder draft.
const server = vi.hoisted(() => ({
  POST: vi.fn(async (path: string) => {
    const ok = new Response(null, { status: 200 });
    if (path.endsWith("/payment")) {
      return {
        data: {
          id: "p-1",
          case_id: "c-1",
          amount_paise: 150_000,
          method: "upi",
          occurred_on: "2026-12-11",
          receipt_no: 7,
          recorded_at: "2026-12-11T12:00:00Z",
        },
        response: ok,
      };
    }
    return {
      data: {
        language: "ta",
        body: "வணக்கம் Murugan, ₹1,500 பாக்கி",
        gloss_en: "Hello Murugan, ₹1,500 is pending",
        flags: [],
        source: "template",
      },
      response: ok,
    };
  }),
}));
vi.mock("@/lib/api/client", () => ({ api: server }));

function render(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return rtlRender(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const murugan = { name: "Murugan Selvam", phone: "+919800000011", language: "ta" as const };

describe("FeeAsk", () => {
  beforeEach(() => {
    server.POST.mockClear();
  });

  it("asks whether the client paid the appearance fee, with the day in full", () => {
    render(
      <FeeAsk
        hearingId="h-1"
        hearingDate="2026-12-11"
        amountPaise={150_000}
        client={murugan}
        onDone={() => {}}
      />,
    );
    expect(screen.getByRole("heading", { name: "Did Murugan pay?" })).toBeInTheDocument();
    expect(screen.getByText("₹1,500")).toBeInTheDocument();
    expect(screen.getByText("For Friday, 11 December 2026")).toBeInTheDocument();
  });

  it("records the payment only on the lawyer's tap, with how it was paid", async () => {
    render(
      <FeeAsk
        hearingId="h-1"
        hearingDate="2026-12-11"
        amountPaise={150_000}
        client={murugan}
        onDone={() => {}}
      />,
    );
    expect(server.POST).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("radio", { name: "UPI" }));
    fireEvent.click(screen.getByRole("button", { name: /Yes, ₹1,500 paid/ }));
    await screen.findByText("Paid · receipt No. 7");
    expect(server.POST).toHaveBeenCalledWith(
      "/api/hearings/{hearing_id}/payment",
      expect.objectContaining({
        params: { path: { hearing_id: "h-1" } },
        body: expect.objectContaining({ method: "upi" }),
      }),
    );
  });

  it("Not yet drafts a reminder to share, and sends nothing itself", async () => {
    render(
      <FeeAsk
        hearingId="h-1"
        hearingDate="2026-12-11"
        amountPaise={150_000}
        client={murugan}
        onDone={() => {}}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Not yet" }));
    await screen.findByText(/₹1,500 பாக்கி/);
    const share = screen.getByRole("link", { name: /Share on WhatsApp/ });
    expect(share.getAttribute("href")).toContain("https://wa.me/919800000011?text=");
    // Only the reminder draft was asked for: no payment, nothing sent.
    expect(server.POST).toHaveBeenCalledTimes(1);
    expect(server.POST).toHaveBeenCalledWith(
      "/api/hearings/{hearing_id}/fee-reminder",
      expect.objectContaining({ body: { language: "ta" } }),
    );
  });

  it("Later goes on to the client update", () => {
    const done = vi.fn();
    render(
      <FeeAsk
        hearingId="h-1"
        hearingDate="2026-12-11"
        amountPaise={150_000}
        client={murugan}
        onDone={done}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Later" }));
    expect(done).toHaveBeenCalled();
  });
});

describe("unpaidAppearances", () => {
  it("lists charged, unpaid hearings oldest first, and nothing else", () => {
    const base = demoDiary(new Date(2026, 11, 14));
    const [a, b] = base.cases;
    if (!a || !b) throw new Error("demo diary changed");
    const fee = (amountPaise: number, paid: boolean) => ({ amountPaise, paid, receiptNo: null });
    const diary: Diary = {
      ...base,
      cases: [
        {
          ...a,
          balancePaise: 150_000,
          history: [
            {
              ...(a.history[0] as Diary["cases"][0]["history"][0]),
              id: "x",
              date: "2026-12-11",
              fee: fee(150_000, false),
            },
            {
              ...(a.history[0] as Diary["cases"][0]["history"][0]),
              id: "y",
              date: "2026-12-04",
              fee: fee(150_000, true),
            },
          ],
        },
        {
          ...b,
          balancePaise: 200_000,
          history: [
            {
              ...(b.history[0] as Diary["cases"][0]["history"][0]),
              id: "z",
              date: "2026-12-01",
              fee: fee(200_000, false),
            },
          ],
        },
      ],
    };
    expect(unpaidAppearances(diary).map((u) => u.hearing.id)).toEqual(["z", "x"]);
    // Settled overall, by a payment not tied to a hearing: no more reminders for that client.
    const settled = {
      ...diary,
      cases: diary.cases.map((c, i) => (i === 1 ? { ...c, balancePaise: 0 } : c)),
    };
    expect(unpaidAppearances(settled).map((u) => u.hearing.id)).toEqual(["x"]);
  });
});

describe("paiseFromText", () => {
  it("reads rupees as the lawyer types them", () => {
    expect(paiseFromText("1500")).toBe(150_000);
    expect(paiseFromText("1,50,000")).toBe(15_000_000);
    expect(paiseFromText("₹ 2,000")).toBe(200_000);
    expect(paiseFromText("")).toBeNull();
    expect(paiseFromText("0")).toBeNull();
    expect(paiseFromText("12.5")).toBeNull();
  });
});

describe("filing a case from the mic", () => {
  const heard = <T,>(v: T, status: Schemas["FieldStatus"] = "ok") => ({ value: v, status });
  const draft = {
    transcript: "New case, Murugan against Selvi, 1,500 per hearing, 5,000 advance paid.",
    petitioner: heard("Murugan"),
    respondent: heard("Selvi"),
    our_side: heard("petitioner"),
    case_type: heard("civil"),
    case_number: heard("O.S. No. 12 of 2026"),
    fee: { kind: heard("per_appearance"), appearance_fee_paise: heard(150_000) },
    advance_paise: heard(500_000),
    advance_status: heard("paid"),
    opposite_advocate: heard("Rani"),
    contacts: [{ name: heard("Lakshmi"), role: heard("family"), relation: heard("wife") }],
  } as Parameters<typeof toNewCase>[0];

  it("keeps the fee, our side, the advance and the people", () => {
    const c = toNewCase(draft);
    expect(c.fee).toEqual({
      kind: "per_appearance",
      appearance_fee_paise: 150_000,
      total_paise: null,
    });
    expect(c.ourSide).toBe("petitioner");
    expect(c.caseType).toBe("civil");
    expect(c.oppositeAdvocate).toBe("Rani");
    expect(c.advancePaise).toBe(500_000);
    expect(c.advancePaid).toBe(true);
    expect(c.contacts).toEqual([
      { name: "Lakshmi", role: "family", relation: "wife", phone: null },
    ]);
  });

  it("never takes an advance as paid unless it was said to be", () => {
    const c = toNewCase({ ...draft, advance_status: heard("not_said", "ambiguous") });
    expect(c.advancePaise).toBe(500_000);
    expect(c.advancePaid).toBe(false);
  });

  it("files every amount said, with a kind only when it is clear", () => {
    const total = heard(1_500_000);
    const each = heard(100_000);
    const filed = (fee: Parameters<typeof toNewCase>[0]["fee"]) => feeToFile({ ...draft, fee });
    expect(filed({})).toBeNull();
    expect(filed({ total_paise: total })).toEqual({
      kind: null,
      appearance_fee_paise: null,
      total_paise: 1_500_000,
    });
    expect(filed({ kind: heard("fixed"), total_paise: total })?.kind).toBe("fixed");
    // An amount per hearing is a per-appearance fee even when the kind wasn't said.
    expect(filed({ appearance_fee_paise: each })?.kind).toBe("per_appearance");
    // A kind that doesn't fit the amount is left for the lawyer, never charged on a guess.
    expect(filed({ kind: heard("fixed"), appearance_fee_paise: each })).toEqual({
      kind: null,
      appearance_fee_paise: 100_000,
      total_paise: null,
    });
    expect(filed({ kind: heard("fixed"), total_paise: total, appearance_fee_paise: each })).toEqual(
      { kind: "fixed", appearance_fee_paise: 100_000, total_paise: 1_500_000 },
    );
  });

  it("keeps a phone heard before the name, and an advance with no fee", () => {
    const c = toNewCase({
      ...draft,
      our_side: undefined,
      fee: {},
      client_phone: heard("+919800000066"),
      contacts: [{ relation: heard("brother"), phone: heard("+919800000077") }],
    });
    expect(c.clientPhone).toBe("+919800000066");
    expect(c.fee).toBeNull();
    expect(c.advancePaise).toBe(500_000);
    expect(c.contacts).toEqual([
      { name: null, role: "other", relation: "brother", phone: "+919800000077" },
    ]);
  });
});

describe("caseFromApi", () => {
  it("reads the fee, the money and each hearing's fee", () => {
    const c = caseFromApi({
      id: "c-1",
      case_number: "O.S. No. 12 of 2026",
      petitioner: "Murugan",
      respondent: "Selvi",
      title: "Murugan vs Selvi",
      client_language: "ta",
      fee: {
        kind: "per_appearance",
        appearance_fee_paise: 150_000,
        total_paise: null,
        advance_paise: null,
        effective_from: "2026-12-01",
      },
      billed_paise: 300_000,
      paid_paise: 150_000,
      balance_paise: 150_000,
      history: [
        {
          id: "h-1",
          case_id: "c-1",
          hearing_date: "2026-12-11",
          outcome: "adjourned",
          raw_transcript: "x",
          confirmed_at: "2026-12-11T10:00:00Z",
          appeared: true,
          fee: { amount_paise: 150_000, paid: false, receipt_no: null },
        },
      ],
      open_tasks: [],
    } as unknown as Schemas["CaseDetail"]);
    expect(c.fee?.eachPaise).toBe(150_000);
    expect(c.balancePaise).toBe(150_000);
    expect(c.history[0]?.fee).toEqual({ amountPaise: 150_000, paid: false, receiptNo: null });
    expect({ ...NO_MONEY, ...c }.money).toEqual([]);
  });
});
