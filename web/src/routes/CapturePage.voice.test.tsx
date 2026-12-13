import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createBrowserHistory,
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  RouterProvider,
} from "@tanstack/react-router";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useCaptureStore } from "@/features/capture/store";
import { SAMPLE_DRAFT } from "@/features/confirm/sampleDraft";
import type { UnderstandResult } from "@/lib/api/client";
import type { Checked, SpeechLang, Understanding } from "@/lib/audio/speech";
import { CapturePage } from "./CapturePage";

const extract = vi.fn();
vi.mock("@/lib/api/queries", async (original) => ({
  ...(await original<typeof import("@/lib/api/queries")>()),
  useCapabilities: () => ({ data: undefined }),
  useUnderstand: () => ({ mutateAsync: extract }),
}));
vi.mock("@/lib/audio/speech", async (original) => ({
  ...(await original<typeof import("@/lib/audio/speech")>()),
  pickEngine: () => "stream",
}));

// The mic itself is lib/audio's business: here it "hears" the words and hands over whatever
// reading the speech socket would have sent.
let heard: Understanding | undefined;
vi.mock("@/features/capture/VoiceCapture", () => ({
  VoiceCapture: (props: { onHeard: (t: string, lang: SpeechLang, u?: Understanding) => void }) => (
    <button type="button" onClick={() => props.onHeard(SAMPLE_DRAFT.transcript, "ta_en", heard)}>
      Speak
    </button>
  ),
}));

function socketReading(first: UnderstandResult | null) {
  let finish: (c: Checked | null) => void = () => {};
  const last = new Promise<Checked | null>((r) => {
    finish = r;
  });
  return {
    understanding: { first: Promise.resolve(first), last, close: vi.fn() },
    finish: (c: Checked | null) => finish(c),
  };
}

const hearing = (ai_pending: boolean): UnderstandResult =>
  ({
    intent: "hearing_update",
    confidence: 0.9,
    source: "rules",
    ai_pending,
    hearing: SAMPLE_DRAFT,
    choices: [],
    flags: [],
    timings_ms: {},
  }) as UnderstandResult;

function renderCapture(real?: "from-home") {
  const root = createRootRoute({ component: () => <Outlet /> });
  const capture = createRoute({
    getParentRoute: () => root,
    path: "/capture",
    component: CapturePage,
    validateSearch: (): { case?: string; outbox?: string } => ({}),
  });
  const home = createRoute({ getParentRoute: () => root, path: "/", component: () => <p>Home</p> });
  // Only the browser's own history asks before going back, so those tests use it.
  if (real) window.history.replaceState(null, "", "/");
  const history = real
    ? createBrowserHistory()
    : createMemoryHistory({ initialEntries: ["/capture"] });
  if (real) history.push("/capture");
  const router = createRouter({ routeTree: root.addChildren([home, capture]), history });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return history;
}

describe("The one mic, spoken", () => {
  beforeEach(() => {
    extract.mockReset();
    useCaptureStore.getState().reset();
    heard = undefined;
  });

  it("shows the card from the speech socket's reading, with no second request", async () => {
    heard = socketReading(hearing(false)).understanding;
    renderCapture();
    fireEvent.click(await screen.findByRole("button", { name: "Speak" }));
    expect(await screen.findByText("O.S. No. 412 of 2025", { exact: false })).toBeInTheDocument();
    expect(extract).not.toHaveBeenCalled();
  });

  it("asks over HTTP, as Tanglish, when the socket sent no reading", async () => {
    heard = socketReading(null).understanding;
    extract.mockResolvedValue(hearing(false));
    renderCapture();
    fireEvent.click(await screen.findByRole("button", { name: "Speak" }));
    await screen.findByText("O.S. No. 412 of 2025", { exact: false });
    expect(extract).toHaveBeenCalledWith({
      transcript: SAMPLE_DRAFT.transcript,
      language: "ta_en",
    });
  });

  it("marks what the AI check changed on the card that is already showing", async () => {
    const socket = socketReading(hearing(true));
    heard = socket.understanding;
    renderCapture();
    fireEvent.click(await screen.findByRole("button", { name: "Speak" }));
    await screen.findByText("O.S. No. 412 of 2025", { exact: false });

    const checked = {
      ...SAMPLE_DRAFT,
      next_purpose: { value: "Cross-examination", status: "ok", evidence: "cross-examination" },
    } as typeof SAMPLE_DRAFT;
    socket.finish({
      result: { ...hearing(false), source: "llm", hearing: checked },
      changed: ["next_purpose"],
    });
    expect(
      await screen.findByText(/A second look at your words changed the purpose/),
    ).toBeInTheDocument();
    expect(screen.getByText("Cross-examination")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
  });
});

describe("Capture, going back", () => {
  beforeEach(() => {
    extract.mockReset();
    useCaptureStore.getState().reset();
    heard = undefined;
  });

  it("the phone's back on a card goes to the words, not out of the screen", async () => {
    heard = socketReading(hearing(false)).understanding;
    const history = renderCapture("from-home");
    fireEvent.click(await screen.findByRole("button", { name: "Speak" }));
    await screen.findByRole("heading", { name: "Check the entry" });

    history.back();
    expect(await screen.findByLabelText("What to note or ask")).toHaveValue(
      SAMPLE_DRAFT.transcript,
    );
    // The browser puts the blocked entry back a moment later.
    await waitFor(() => expect(window.location.pathname).toBe("/capture"));
    await new Promise((r) => setTimeout(r, 50));

    history.back();
    expect(await screen.findByText("Home")).toBeInTheDocument();
  });

  it("the phone's back while adding to a new case by voice returns to its card", async () => {
    heard = socketReading(null).understanding;
    // Fictional names.
    extract.mockResolvedValue({
      ...hearing(false),
      intent: "new_case",
      hearing: null,
      new_case: {
        transcript: "Murugan versus Selvam.",
        petitioner: { value: "Murugan", status: "ok" },
        respondent: { value: "Selvam", status: "ok" },
      },
    });
    const history = renderCapture("from-home");
    fireEvent.click(await screen.findByRole("button", { name: "Speak" }));
    fireEvent.click(await screen.findByRole("button", { name: /Add by voice/ }));
    await screen.findByRole("button", { name: "Speak" });

    history.back();
    expect(await screen.findByRole("heading", { name: "New case" })).toBeInTheDocument();
    expect(screen.getAllByText("Selvam").length).toBeGreaterThan(0);
    await waitFor(() => expect(window.location.pathname).toBe("/capture"));
  });

  it("the back button on the typing screen returns to where the lawyer came from", async () => {
    heard = socketReading(hearing(false)).understanding;
    const history = renderCapture("from-home");
    fireEvent.click(await screen.findByRole("button", { name: "Speak" }));
    fireEvent.click(await screen.findByRole("button", { name: "Edit words" }));
    fireEvent.click(await screen.findByRole("button", { name: "Back" }));
    expect(await screen.findByText("Home")).toBeInTheDocument();
    expect(history.location.pathname).toBe("/");
  });
});
