import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { SpeechEvents } from "@/lib/audio/speech";
import { ConfirmCard } from "./ConfirmCard";
import { withChosenCase } from "./draft";
import { SAMPLE_DRAFT } from "./sampleDraft";

const noop = () => {};

// The phone's recognizer, played by the test.
let heard: SpeechEvents | null = null;
vi.mock("@/lib/audio/speech", async (original) => ({
  ...(await original<typeof import("@/lib/audio/speech")>()),
  startListening: (_engine: string, _lang: string, e: SpeechEvents) => {
    heard = e;
    return { stop: vi.fn(), cancel: vi.fn() };
  },
}));

const FIFTEENTH = {
  ...SAMPLE_DRAFT,
  next_date: {
    value: "2027-01-15",
    status: "inferred" as const,
    evidence: "change the date to 15 January",
    note: "Year not said; assumed 2027.",
  },
};

describe("ConfirmCard", () => {
  it("shows the next date in full and flags an assumed year", () => {
    render(
      <ConfirmCard draft={SAMPLE_DRAFT} onConfirm={noop} onStartOver={noop} onDiscard={noop} />,
    );
    expect(screen.getByText("18")).toBeInTheDocument();
    expect(screen.getByText("Monday")).toBeInTheDocument();
    expect(screen.getByText("Year assumed")).toBeInTheDocument();
    expect(screen.getByText("Ramesh vs Suresh")).toBeInTheDocument();
  });

  it("saves a settled entry with the lawyer's corrections", () => {
    const onConfirm = vi.fn();
    render(
      <ConfirmCard
        draft={SAMPLE_DRAFT}
        onConfirm={onConfirm}
        onStartOver={noop}
        onDiscard={noop}
      />,
    );
    fireEvent.click(screen.getByRole("radio", { name: "Heard" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
    expect(onConfirm).toHaveBeenCalledWith(
      expect.objectContaining({
        outcome: "heard",
        next_date: "2027-01-18",
        corrections: [
          expect.objectContaining({ field: "outcome", from: "adjourned", to: "heard" }),
        ],
      }),
    );
  });

  it("blocks saving and says why when nothing was understood", () => {
    const onConfirm = vi.fn();
    render(
      <ConfirmCard
        draft={{
          transcript: "hmm",
          input_language: "en",
          hearing_date: "2026-11-30",
          extraction_source: "rules",
        }}
        onConfirm={onConfirm}
        onStartOver={noop}
        onDiscard={noop}
      />,
    );
    expect(screen.getByRole("button", { name: "Confirm and save" })).toBeDisabled();
    expect(screen.getByText("Choose which case this is.")).toBeInTheDocument();
    expect(screen.getByText("No next date yet")).toBeInTheDocument();
  });

  it("fixes the next date from the sheet", () => {
    render(
      <ConfirmCard draft={SAMPLE_DRAFT} onConfirm={noop} onStartOver={noop} onDiscard={noop} />,
    );
    fireEvent.click(screen.getByText("18"));
    fireEvent.change(screen.getByLabelText("Date of the next hearing"), {
      target: { value: "2027-01-19" },
    });
    expect(screen.getByText("Tuesday, 19 January 2027")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Use this date/ }));
    expect(screen.getByText("19")).toBeInTheDocument();
    expect(screen.queryByText("Year assumed")).not.toBeInTheDocument();
  });

  it("asks which case when the update names a different one than the lawyer tapped", () => {
    const onConfirm = vi.fn();
    const tapped = {
      id: "case-9",
      caseNumber: "H.M.O.P. No. 156 of 2025",
      title: "Lakshmi vs Muthu",
    };
    render(
      <ConfirmCard
        draft={withChosenCase(SAMPLE_DRAFT, tapped)}
        tappedCaseId={tapped.id}
        onConfirm={onConfirm}
        onStartOver={noop}
        onDiscard={noop}
      />,
    );
    expect(screen.getByRole("button", { name: "Confirm and save" })).toBeDisabled();
    expect(
      screen.getByText("You tapped one case, but the update names another"),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Which case\?/ }));
    expect(screen.getByText("Tapped on Today")).toBeInTheDocument();
    expect(screen.getByText("Named in the update")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Lakshmi vs Muthu/ }));

    fireEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
    expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ case_id: "case-9" }));
  });

  it("types a fix, shows what changed, and undoes it", async () => {
    const correct = vi.fn().mockResolvedValue({
      draft: FIFTEENTH,
      changed: ["next_date"],
      understood: true,
    });
    render(
      <ConfirmCard
        draft={SAMPLE_DRAFT}
        correct={correct}
        onConfirm={noop}
        onStartOver={noop}
        onDiscard={noop}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Type a fix" }));
    const sheet = screen.getByRole("dialog", { name: "Say the fix" });
    fireEvent.change(within(sheet).getByLabelText("Type the fix"), {
      target: { value: "change the date to 15 January" },
    });
    fireEvent.click(within(sheet).getByRole("button", { name: "Make the change" }));

    await screen.findByText(/the next date\./);
    expect(correct).toHaveBeenCalledWith(
      expect.objectContaining({ transcript: SAMPLE_DRAFT.transcript }),
      "change the date to 15 January",
    );
    expect(screen.getByText("15")).toBeInTheDocument();
    expect(screen.getByText("Friday")).toBeInTheDocument();
    expect(screen.getByText("Year assumed")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(screen.getByText("18")).toBeInTheDocument();
    expect(screen.getByText("Monday")).toBeInTheDocument();
  });

  it("says so when it didn't understand, and changes nothing", async () => {
    const correct = vi.fn().mockResolvedValue({
      draft: SAMPLE_DRAFT,
      changed: [],
      understood: false,
      message: "Didn't understand the change. Say it again, e.g. “change the date to 15 January”.",
    });
    render(
      <ConfirmCard
        draft={SAMPLE_DRAFT}
        correct={correct}
        onConfirm={noop}
        onStartOver={noop}
        onDiscard={noop}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Type a fix" }));
    const sheet = screen.getByRole("dialog", { name: "Say the fix" });
    fireEvent.change(within(sheet).getByLabelText("Type the fix"), {
      target: { value: "the weather is nice" },
    });
    fireEvent.click(within(sheet).getByRole("button", { name: "Make the change" }));
    expect(await within(sheet).findByRole("alert")).toHaveTextContent("Didn't understand");
    expect(screen.getByText("18")).toBeInTheDocument();
  });

  it("listens from the tap and sends what it heard", async () => {
    const correct = vi.fn().mockResolvedValue({
      draft: FIFTEENTH,
      changed: ["next_date"],
      understood: true,
    });
    render(
      <ConfirmCard
        draft={SAMPLE_DRAFT}
        correct={correct}
        engine="browser"
        onConfirm={noop}
        onStartOver={noop}
        onDiscard={noop}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Fix by voice" }));
    expect(screen.getByText("LISTENING")).toBeInTheDocument();
    act(() => heard?.onPartial("change the date"));
    expect(screen.getByText("change the date")).toBeInTheDocument();
    act(() => heard?.onEnd({ transcript: "change the date to 15 January", reason: "pause" }));
    await waitFor(() =>
      expect(correct).toHaveBeenCalledWith(expect.anything(), "change the date to 15 January"),
    );
    await screen.findByText(/the next date\./);
  });
});
