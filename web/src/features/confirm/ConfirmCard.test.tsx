import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { HearingDraft } from "@/lib/api/client";
import { ConfirmCard } from "./ConfirmCard";
import { withChosenCase } from "./draft";
import { SAMPLE_DRAFT } from "./sampleDraft";

const noop = () => {};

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

  it("charges the case's appearance fee unless the lawyer says they didn't appear", () => {
    const onConfirm = vi.fn();
    render(
      <ConfirmCard
        draft={SAMPLE_DRAFT}
        onConfirm={onConfirm}
        onStartOver={noop}
        onDiscard={noop}
        appearanceFee={() => 150_000}
      />,
    );
    fireEvent.click(screen.getByRole("radio", { name: "Heard" }));
    const appeared = screen.getByRole("switch", { name: "₹1,500 added to the bill" });
    expect(appeared).toBeChecked();
    fireEvent.click(appeared);
    expect(screen.getByRole("switch", { name: "Nothing charged" })).not.toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
    expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ appeared: false }));
  });

  it("shows no fee line for a case without a per-appearance fee, and saves as appeared", () => {
    const onConfirm = vi.fn();
    render(
      <ConfirmCard
        draft={SAMPLE_DRAFT}
        onConfirm={onConfirm}
        onStartOver={noop}
        onDiscard={noop}
        appearanceFee={() => null}
      />,
    );
    expect(screen.queryByRole("switch")).toBeNull();
    fireEvent.click(screen.getByRole("radio", { name: "Heard" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
    expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ appeared: true }));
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

  it("applies a typed correction, highlights what changed, and still waits for the tap", async () => {
    const onConfirm = vi.fn();
    const onCorrect = vi.fn(async (draft: HearingDraft, utterance: string) => ({
      understood: true,
      changed: ["next_date"],
      draft: {
        ...draft,
        next_date: { value: "2026-12-07", status: "ok" as const, evidence: utterance },
      },
    }));
    render(
      <ConfirmCard
        draft={SAMPLE_DRAFT}
        engine="none"
        onCorrect={onCorrect}
        onConfirm={onConfirm}
        onStartOver={noop}
        onDiscard={noop}
      />,
    );
    // No voice on this phone: the mic button opens typing.
    fireEvent.click(screen.getByRole("button", { name: "Type a correction" }));
    fireEvent.change(screen.getByLabelText("Type the fix"), {
      target: { value: "no, next date is Monday" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Apply" }));

    expect(await screen.findByText("Amended")).toBeInTheDocument();
    expect(onCorrect).toHaveBeenCalledWith(
      expect.objectContaining({ transcript: SAMPLE_DRAFT.transcript }),
      "no, next date is Monday",
    );
    expect(screen.getByText("7")).toBeInTheDocument();
    expect(screen.getByText(/just changed: check it/)).toBeInTheDocument();
    expect(onConfirm).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
    expect(onConfirm).toHaveBeenCalledWith(
      expect.objectContaining({
        next_date: "2026-12-07",
        corrections: [expect.objectContaining({ field: "next_date", to: "2026-12-07" })],
      }),
    );
  });

  it("says so and changes nothing when the correction isn't understood", async () => {
    render(
      <ConfirmCard
        draft={SAMPLE_DRAFT}
        onCorrect={async (draft) => ({
          understood: false,
          changed: [],
          draft,
          message: "Didn't catch which field to change. Tap the field to edit it.",
        })}
        onConfirm={noop}
        onStartOver={noop}
        onDiscard={noop}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Type a correction" }));
    fireEvent.change(screen.getByLabelText("Type the fix"), { target: { value: "hmm" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("Nothing on the card changed."),
    );
    expect(screen.getByText("18")).toBeInTheDocument();
  });

  it("undoes a fix, putting the card back exactly as it was", async () => {
    const onConfirm = vi.fn();
    render(
      <ConfirmCard
        draft={SAMPLE_DRAFT}
        onCorrect={async (draft, utterance) => ({
          understood: true,
          changed: ["next_date"],
          draft: {
            ...draft,
            next_date: { value: "2026-12-07", status: "ok", evidence: utterance },
          },
        })}
        onConfirm={onConfirm}
        onStartOver={noop}
        onDiscard={noop}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Type a correction" }));
    fireEvent.change(screen.getByLabelText("Type the fix"), {
      target: { value: "no, next date is Monday" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Apply" }));
    fireEvent.click(await screen.findByRole("button", { name: "Undo" }));

    expect(screen.getByText(/Undone/)).toBeInTheDocument();
    expect(screen.getByText("18")).toBeInTheDocument();
    expect(screen.getByText("Year assumed")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
    expect(onConfirm).toHaveBeenCalledWith(
      expect.objectContaining({ next_date: "2027-01-18", corrections: [] }),
    );
  });

  it("stops offering Undo once the lawyer edits the card", async () => {
    render(
      <ConfirmCard
        draft={SAMPLE_DRAFT}
        onCorrect={async (draft, utterance) => ({
          understood: true,
          changed: ["next_date"],
          draft: {
            ...draft,
            next_date: { value: "2026-12-07", status: "ok", evidence: utterance },
          },
        })}
        onConfirm={noop}
        onStartOver={noop}
        onDiscard={noop}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Type a correction" }));
    fireEvent.change(screen.getByLabelText("Type the fix"), {
      target: { value: "no, next date is Monday" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByRole("button", { name: "Undo" })).toBeInTheDocument();

    // Undoing now would throw this tap edit away, so Undo goes.
    fireEvent.click(screen.getByRole("radio", { name: "Heard" }));
    expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
    expect(screen.getByText("7")).toBeInTheDocument();
  });

  it("takes the year warning down once the lawyer sets the date", () => {
    render(
      <ConfirmCard
        draft={{ ...SAMPLE_DRAFT, flags: ["Year not said for the next date: assumed 2027."] }}
        onConfirm={noop}
        onStartOver={noop}
        onDiscard={noop}
      />,
    );
    expect(screen.getByText("Year not said for the next date: assumed 2027.")).toBeInTheDocument();
    fireEvent.click(screen.getByText("18"));
    fireEvent.change(screen.getByLabelText("Date of the next hearing"), {
      target: { value: "2026-12-07" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Use this date/ }));
    expect(
      screen.queryByText("Year not said for the next date: assumed 2027."),
    ).not.toBeInTheDocument();
  });
});
