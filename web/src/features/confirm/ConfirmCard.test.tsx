import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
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
});
