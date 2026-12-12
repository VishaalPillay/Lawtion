import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { type DiaryCase, demoDiary } from "@/features/diary/diary";
import { CaseMoney } from "./CaseMoney";

// The reminder's own text comes from the server; here only that it opens, and for which.
vi.mock("./ReminderMessage", () => ({
  ReminderMessage: ({ hearingId }: { hearingId: string }) => <p>Reminder for {hearingId}</p>,
}));

function lakshmi(paid: boolean): DiaryCase {
  const base = demoDiary(new Date(2026, 11, 14)).cases[0];
  const first = base?.history[0];
  if (!base || !first) throw new Error("demo diary changed");
  return {
    ...base,
    clientName: "Lakshmi Narayanan",
    balancePaise: paid ? 0 : 150_000,
    billedPaise: 150_000,
    history: [
      {
        ...first,
        id: "h-7",
        date: "2026-12-11",
        fee: { amountPaise: 150_000, paid, receiptNo: null },
      },
    ],
  };
}

function show(c: DiaryCase, remind?: string, onRemindShown = vi.fn()) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <CaseMoney c={c} remind={remind} onRemindShown={onRemindShown} />
    </QueryClientProvider>,
  );
  return onRemindShown;
}

describe("CaseMoney opened from the 7 pm push", () => {
  it("opens that hearing's reminder at once, and only once", () => {
    const shown = show(lakshmi(false), "h-7");
    expect(screen.getByText("Reminder for h-7")).toBeInTheDocument();
    expect(shown).toHaveBeenCalledTimes(1);
  });

  it("opens nothing for a fee paid since the push", () => {
    const shown = show(lakshmi(true), "h-7");
    expect(screen.queryByText(/Reminder for/)).toBeNull();
    expect(shown).toHaveBeenCalledTimes(1); // the link is still cleared
  });

  it("opens nothing on a plain visit", () => {
    const shown = show(lakshmi(false));
    expect(screen.queryByText(/Reminder for/)).toBeNull();
    expect(shown).not.toHaveBeenCalled();
  });
});
