import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  RouterProvider,
} from "@tanstack/react-router";
import { fireEvent, render, screen } from "@testing-library/react";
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

function renderCapture() {
  const root = createRootRoute({ component: () => <Outlet /> });
  const capture = createRoute({
    getParentRoute: () => root,
    path: "/capture",
    component: CapturePage,
    validateSearch: (): { case?: string; outbox?: string } => ({}),
  });
  const router = createRouter({
    routeTree: root.addChildren([capture]),
    history: createMemoryHistory({ initialEntries: ["/capture"] }),
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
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
