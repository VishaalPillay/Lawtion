import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Answer } from "@/lib/api/client";
import { AnswerView } from "./AnswerView";

const voiced = vi.fn((_lines: unknown, _events: unknown) => () => {});
const phone = vi.fn((_lines: unknown, _events: unknown) => () => {});

vi.mock("@/features/briefing/briefing", async (original) => ({
  ...(await original<typeof import("@/features/briefing/briefing")>()),
  canReadAloud: () => true,
  readAloudVoiced: (lines: unknown, events: unknown) => voiced(lines, events),
  readAloud: (lines: unknown, events: unknown) => phone(lines, events),
}));

// Fictional demo names only.
const answer: Answer = {
  answer_text: "1 case on Friday 11 December 2026: Ramesh vs Suresh (Hall 4).",
  items: [],
  speech_lang: "en",
};

function renderAnswer() {
  render(
    <AnswerView
      transcript="when is ramesh case"
      answer={answer}
      plan={null}
      serverVoice
      onAskAgain={vi.fn()}
      onEditWords={vi.fn()}
      onClose={vi.fn()}
    />,
  );
}

describe("AnswerView, read aloud", () => {
  beforeEach(() => {
    voiced.mockClear();
    phone.mockClear();
  });

  it("does not read the answer aloud by itself", () => {
    renderAnswer();
    expect(screen.getByText(/Ramesh vs Suresh/)).toBeInTheDocument();
    expect(voiced).not.toHaveBeenCalled();
    expect(phone).not.toHaveBeenCalled();
  });

  it("reads it once when the lawyer taps Read it aloud", () => {
    renderAnswer();
    fireEvent.click(screen.getByRole("button", { name: "Read it aloud" }));
    expect(voiced).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Stop reading" })).toBeInTheDocument();
  });
});
