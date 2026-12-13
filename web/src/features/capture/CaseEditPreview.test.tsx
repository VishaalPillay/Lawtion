import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CaseEditDraft } from "@/lib/api/client";
import { asE164, CaseEditPreview } from "./DraftPreview";
import { stepFor } from "./intent";

// Fictional names only.
const update = vi.hoisted(() => ({
  mutate: vi.fn(),
  data: undefined as undefined | object,
  isPending: false,
  isError: false,
  error: null,
}));
const setFee = vi.hoisted(() => ({
  mutate: vi.fn(),
  data: undefined as undefined | object,
  isPending: false,
  isError: false,
  error: null,
}));
vi.mock("@/features/money/money", async (original) => ({
  ...(await original<typeof import("@/features/money/money")>()),
  useSetFee: () => setFee,
}));
const diaryCases = vi.hoisted(() => ({ list: [] as unknown[] }));
vi.mock("@/features/diary/diary", async (original) => ({
  ...(await original<typeof import("@/features/diary/diary")>()),
  useDiary: () => ({ data: { cases: diaryCases.list, tasks: [], demo: true } }),
  useUpdateCase: () => update,
}));

const frame = { onEditWords: vi.fn(), onClose: vi.fn(), onSpeakAgain: vi.fn() };
const ok = <T,>(value: T) => ({ value, status: "ok" as const });
const SAID = "Change the opposing party's name in Murugan versus Selvam from Selvam to Ravi";

const draft = (fields: Partial<CaseEditDraft>): CaseEditDraft =>
  ({
    transcript: SAID,
    input_language: "en",
    case_match: {
      status: "matched",
      case_id: "c-1",
      candidates: [{ case_id: "c-1", title: "Murugan vs Selvam", case_number: null, score: 1 }],
    },
    field: ok("respondent"),
    new_value: ok("Ravi"),
    said_old_value: ok("Selvam"),
    current_value: "Selvam",
    ...fields,
  }) as CaseEditDraft;

beforeEach(() => {
  setFee.mutate.mockClear();
  update.mutate.mockClear();
  update.data = undefined;
  diaryCases.list = [];
});

describe("CaseEditPreview, changing a detail by voice", () => {
  it("shows the old value and changes it only on the lawyer's tap", () => {
    render(<CaseEditPreview draft={draft({})} {...frame} />);
    expect(screen.getByText("Selvam")).toBeInTheDocument();
    expect(screen.getByLabelText("New value")).toHaveValue("Ravi");
    expect(update.mutate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Change it" }));
    expect(update.mutate).toHaveBeenCalledWith({ caseId: "c-1", patch: { respondent: "Ravi" } });
  });

  it("asks what changes when that wasn't clear, never guessing", () => {
    render(
      <CaseEditPreview
        draft={draft({ field: { value: null, status: "missing" }, current_value: null })}
        {...frame}
      />,
    );
    expect(screen.getByRole("button", { name: "Pick what to change" })).toBeDisabled();
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "opposite_advocate" } });
    fireEvent.click(screen.getByRole("button", { name: "Change it" }));
    expect(update.mutate).toHaveBeenCalledWith({
      caseId: "c-1",
      patch: { opposite_advocate: "Ravi" },
    });
  });

  it("asks which case when none was found", () => {
    diaryCases.list = [{ id: "c-2", title: "Kavitha vs Ramesh", caseNumber: "" }];
    render(
      <CaseEditPreview
        draft={draft({ case_match: { status: "none", case_id: null, candidates: [] } })}
        {...frame}
      />,
    );
    expect(screen.getByRole("button", { name: "Pick the case" })).toBeDisabled();
    fireEvent.click(screen.getByRole("radio", { name: /Kavitha vs Ramesh/ }));
    expect(screen.getByRole("button", { name: "Change it" })).toBeEnabled();
  });

  it("won't save a phone that isn't a 10-digit mobile", () => {
    render(
      <CaseEditPreview
        draft={draft({ field: ok("client_phone"), new_value: { value: null, status: "missing" } })}
        {...frame}
      />,
    );
    fireEvent.change(screen.getByLabelText("New value"), { target: { value: "12345" } });
    expect(screen.getByRole("button", { name: "Type a 10-digit mobile number" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("New value"), { target: { value: "98400 12345" } });
    fireEvent.click(screen.getByRole("button", { name: "Change it" }));
    expect(update.mutate).toHaveBeenCalledWith({
      caseId: "c-1",
      patch: { client_phone: "+919840012345" },
    });
  });
});

describe("the mic's change-a-detail result", () => {
  it("opens the change card, not a hearing card", () => {
    const next = stepFor(
      { intent: "case_edit", confidence: 1, case_edit: draft({}) } as never,
      SAID,
    );
    expect(next.step).toBe("edit");
  });

  it("reads typed phones as E.164", () => {
    expect(asE164("98400 12345")).toBe("+919840012345");
    expect(asE164("+91 98400 12345")).toBe("+919840012345");
    expect(asE164("12345")).toBeNull();
  });
});

describe("CaseEditPreview, on a saved case's own page", () => {
  it("takes the case the mic was opened from when the words name none", () => {
    diaryCases.list = [
      { id: "c-2", title: "Kavitha vs Ramesh", caseNumber: "", courtHall: "" },
      { id: "c-3", title: "Joseph vs Prakash", caseNumber: "", courtHall: "" },
    ];
    render(
      <CaseEditPreview
        draft={draft({
          transcript: "Court hall is 4",
          case_match: { status: "none", case_id: null, candidates: [] },
          field: ok("court_hall"),
          new_value: ok("Hall 4"),
          said_old_value: { value: null, status: "missing" },
          current_value: null,
        })}
        tappedCaseId="c-3"
        {...frame}
      />,
    );
    expect(screen.getByRole("radio", { name: /Joseph vs Prakash/ })).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Change it" }));
    expect(update.mutate).toHaveBeenCalledWith({ caseId: "c-3", patch: { court_hall: "Hall 4" } });
  });
});

describe("CaseEditPreview, changing the fee by voice", () => {
  const fee = (field: "appearance_fee" | "advance", paise: number) =>
    draft({
      transcript: "Change the fee in the Murugan case from 1500 to 2000 per appearance",
      field: ok(field),
      new_value: ok(`₹${(paise / 100).toLocaleString("en-IN")}`),
      new_amount_paise: ok(paise),
      said_old_value: ok("₹1,500"),
      current_value: "₹1,500",
    });

  it("agrees the new fee per appearance, keeping the rest of the fee", () => {
    diaryCases.list = [
      {
        id: "c-1",
        title: "Murugan vs Selvam",
        caseNumber: "",
        fee: { kind: "per_appearance", eachPaise: 150_000, totalPaise: 4_000_000 },
        advancePaise: null,
      },
    ];
    render(<CaseEditPreview draft={fee("appearance_fee", 200_000)} {...frame} />);
    expect(screen.getByText("₹1,500")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Change it" }));
    expect(setFee.mutate).toHaveBeenCalledWith({
      caseId: "c-1",
      fee: { kind: "per_appearance", appearance_fee_paise: 200_000, total_paise: 4_000_000 },
    });
    expect(update.mutate).not.toHaveBeenCalled();
  });

  it("changes the advance as a case detail", () => {
    render(<CaseEditPreview draft={fee("advance", 2_500_000)} {...frame} />);
    fireEvent.click(screen.getByRole("button", { name: "Change it" }));
    expect(update.mutate).toHaveBeenCalledWith({
      caseId: "c-1",
      patch: { advance_paise: 2_500_000 },
    });
  });
});
