import {
  createMemoryHistory,
  createRootRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BriefingView } from "./BriefingPage";
import { SAMPLE_BRIEFING } from "./sample";

// Monday evening: the next court day is Tuesday, 1 December 2026.
const NOW = new Date(2026, 10, 30, 19, 30);

// The phone's voice, played by the test: each utterance is kept so it can "start" and "end".
class FakeUtterance {
  lang = "";
  rate = 1;
  voice: unknown = null;
  onstart: (() => void) | null = null;
  onend: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(public text: string) {}
}
let spoken: FakeUtterance[] = [];
const synth = {
  speak: vi.fn((u: FakeUtterance) => spoken.push(u)),
  cancel: vi.fn(),
  getVoices: () => [],
};

async function renderBriefing(props: Partial<Parameters<typeof BriefingView>[0]> = {}) {
  const view = () => (
    <BriefingView briefing={SAMPLE_BRIEFING} which="next" onWhich={vi.fn()} now={NOW} {...props} />
  );
  const router = createRouter({
    routeTree: createRootRoute({ component: view }),
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  render(<RouterProvider router={router} />);
  await screen.findByRole("heading", { level: 1 });
}

describe("Briefing", () => {
  beforeEach(() => {
    spoken = [];
    vi.stubGlobal("speechSynthesis", synth);
    vi.stubGlobal("SpeechSynthesisUtterance", FakeUtterance);
  });
  afterEach(() => vi.unstubAllGlobals());

  it("pins the next court day's board, grouped by hall", async () => {
    await renderBriefing();
    expect(screen.getByRole("heading", { name: "Tomorrow's board." })).toBeInTheDocument();
    expect(screen.getByText("3 hearings, across 2 halls.")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Tomorrow" })).toBeChecked();
    const hall4 = screen.getByRole("region", { name: "Hall 4" });
    expect(within(hall4).getAllByRole("listitem")).toHaveLength(2);
    expect(within(hall4).getByText("for evidence · client Ramesh Kumar")).toBeInTheDocument();
    expect(within(hall4).getByText("2 open tasks")).toBeInTheDocument();
    expect(within(hall4).getByRole("link", { name: /Ramesh vs Suresh/ })).toHaveAttribute(
      "href",
      "/cases/00000000-0000-4000-8000-000000000412",
    );
  });

  it("reads it aloud from the tap, highlighting the hearing being read, and stops", async () => {
    await renderBriefing();
    fireEvent.click(screen.getByRole("button", { name: "Read it aloud" }));
    expect(spoken.map((u) => u.text)[0]).toBe("Monday, 30 November 2026. 3 hearings, in 2 halls.");
    expect(spoken[0]?.lang).toBe("en-IN");

    act(() => spoken[2]?.onstart?.());
    expect(screen.getByRole("link", { name: /Ramesh vs Suresh/ })).toHaveAttribute(
      "aria-current",
      "true",
    );

    fireEvent.click(screen.getByRole("button", { name: "Stop reading" }));
    expect(synth.cancel).toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Read it aloud" })).toBeInTheDocument();
  });

  it("says plainly when nothing is listed, with nothing to read", async () => {
    await renderBriefing({ briefing: { for_date: "2026-12-01", total: 0, halls: [] } });
    expect(screen.getByText("Nothing listed. Enjoy the quiet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Read it aloud" })).not.toBeInTheDocument();
  });

  it("names the weekday when the next court day is after a weekend", async () => {
    await renderBriefing({ now: new Date(2026, 11, 4, 19, 0) });
    expect(screen.getByRole("heading", { name: "Monday's board." })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Monday" })).toBeChecked();
  });
});
