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
import { CapturePage } from "./CapturePage";

// No signal: fetch can't connect, so it throws a TypeError.
const extract = vi.fn();
vi.mock("@/lib/api/queries", async (original) => ({
  ...(await original<typeof import("@/lib/api/queries")>()),
  useCapabilities: () => ({ data: undefined }),
  useUnderstand: () => ({ mutateAsync: extract }),
}));
const queueUpdate = vi.fn().mockResolvedValue("kept-1");
vi.mock("@/lib/offline/outbox", () => ({
  queueUpdate: (...args: unknown[]) => queueUpdate(...args),
  getQueued: vi.fn(),
  removeQueued: vi.fn(),
}));
vi.mock("@/lib/audio/speech", async (original) => ({
  ...(await original<typeof import("@/lib/audio/speech")>()),
  pickEngine: () => "none",
}));

function renderCapture() {
  const root = createRootRoute({ component: () => <Outlet /> });
  const capture = createRoute({
    getParentRoute: () => root,
    path: "/capture",
    component: CapturePage,
    validateSearch: (s: Record<string, unknown>): { case?: string; outbox?: string } =>
      typeof s.case === "string" ? { case: s.case } : {},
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

describe("Capture with no signal", () => {
  beforeEach(() => {
    extract.mockReset();
    queueUpdate.mockClear();
  });

  it("keeps the words on the phone instead of losing them", async () => {
    extract.mockRejectedValue(new TypeError("Failed to fetch"));
    renderCapture();
    fireEvent.change(await screen.findByLabelText("What to note or ask"), {
      target: { value: "Ramesh versus Suresh adjourned to 18 January" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Understand it" }));
    expect(await screen.findByRole("heading", { name: "Kept on this phone." })).toBeInTheDocument();
    expect(queueUpdate).toHaveBeenCalledWith({
      text: "Ramesh versus Suresh adjourned to 18 January",
      language: "en",
      caseId: undefined,
    });
  });

  it("shows the server's error when the server answered, and keeps nothing", async () => {
    extract.mockRejectedValue(new Error("Could not reach LAWTION to understand that"));
    renderCapture();
    fireEvent.change(await screen.findByLabelText("What to note or ask"), {
      target: { value: "Ramesh versus Suresh adjourned" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Understand it" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not reach LAWTION");
    expect(queueUpdate).not.toHaveBeenCalled();
  });

  it("keeps the words straight away when the phone says it's offline", async () => {
    const online = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    renderCapture();
    fireEvent.change(await screen.findByLabelText("What to note or ask"), {
      target: { value: "Ramesh versus Suresh adjourned to 18 January" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Understand it" }));
    expect(await screen.findByRole("heading", { name: "Kept on this phone." })).toBeInTheDocument();
    expect(extract).not.toHaveBeenCalled();
    online.mockRestore();
  });
});

describe("The one mic's result screens", () => {
  beforeEach(() => {
    extract.mockReset();
    useCaptureStore.getState().reset(); // the store outlives each render
  });

  const ask = async (words: string) => {
    renderCapture();
    fireEvent.change(await screen.findByLabelText("What to note or ask"), {
      target: { value: words },
    });
    fireEvent.click(screen.getByRole("button", { name: "Understand it" }));
  };

  it("sends typed words to the one mic as English", async () => {
    extract.mockResolvedValue({
      intent: "question",
      confidence: 0.9,
      source: "rules",
      ai_pending: false,
      answer: { answer_text: "Nothing is listed.", items: [], speech_lang: "en" },
    });
    await ask("naalaikku enna case");
    await screen.findByRole("heading", { name: "From your diary" });
    expect(extract).toHaveBeenCalledWith({ transcript: "naalaikku enna case", language: "en" });
  });

  it("answers a question from the diary, with the cases it names", async () => {
    extract.mockResolvedValue({
      intent: "question",
      confidence: 0.9,
      source: "rules",
      ai_pending: false,
      answer: {
        answer_text: "1 case on Friday 11 December 2026: Ramesh vs Suresh (Hall 4).",
        items: [{ title: "Ramesh vs Suresh", detail: "Hall 4", on_date: "2026-12-11" }],
        speech_lang: "en",
      },
    });
    await ask("What do I have tomorrow?");
    expect(await screen.findByRole("region", { name: "Answer" })).toHaveTextContent(
      "1 case on Friday 11 December 2026",
    );
    expect(screen.getByText("Friday, 11 December 2026 · Hall 4")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Ask something else/ })).toBeInTheDocument();
  });

  it("asks which one when unclear, then opens the picked card unsaved", async () => {
    const draft = { transcript: "Murugan 2,000", amount_paise: { value: 200_000, status: "ok" } };
    extract.mockResolvedValue({
      intent: "unclear",
      confidence: 0.4,
      source: "rules",
      ai_pending: false,
      choices: [
        { intent: "payment", label: "A payment from Murugan", draft },
        { intent: "new_case", label: "A new case", draft: { transcript: "Murugan 2,000" } },
      ],
    });
    await ask("Murugan 2,000");
    expect(await screen.findByRole("heading", { name: "Which did you mean?" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "A payment from Murugan" }));
    expect(await screen.findByRole("heading", { name: "Payment" })).toBeInTheDocument();
    expect(screen.getByText("₹2,000")).toBeInTheDocument();
  });

  it("shows a new case with nothing read as plainly not read, not saved", async () => {
    extract.mockResolvedValue({
      intent: "new_case",
      confidence: 0.8,
      source: "rules",
      ai_pending: false,
      new_case: { transcript: "New case for Murugan" },
    });
    await ask("New case for Murugan");
    expect(await screen.findByRole("heading", { name: "New case" })).toBeInTheDocument();
    expect(screen.getByText(/Couldn't read the details/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add case number" })).toBeInTheDocument();
  });

  it("adds what was missing to the same new case, by voice or typing", async () => {
    // Fictional names. First the card, then only the missing phone is said.
    const first = "Murugan versus Selvam. My client is Murugan.";
    const parties = {
      petitioner: { value: "Murugan", status: "ok" },
      respondent: { value: "Selvam", status: "ok" },
      our_side: { value: "petitioner", status: "ok" },
      client_name: { value: "Murugan", status: "ok" },
    };
    extract.mockResolvedValueOnce({
      intent: "new_case",
      confidence: 0.9,
      source: "rules",
      ai_pending: false,
      new_case: { transcript: first, ...parties },
    });
    await ask(first);
    fireEvent.click(await screen.findByRole("button", { name: /Add by voice/ }));

    const both = `${first} My client's phone is 98400 12345.`;
    extract.mockResolvedValueOnce({
      intent: "new_case",
      confidence: 1,
      source: "rules",
      ai_pending: false,
      new_case: {
        transcript: both,
        ...parties,
        client_phone: { value: "+919840012345", status: "ok" },
      },
    });
    fireEvent.change(await screen.findByLabelText("What to note or ask"), {
      target: { value: "My client's phone is 98400 12345." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Understand it" }));

    // Read together with the card's own words, as a new case: no "which did you mean?".
    expect(extract).toHaveBeenLastCalledWith({
      transcript: both,
      language: "en",
      screen: "new_case",
    });
    expect(await screen.findByRole("heading", { name: "New case" })).toBeInTheDocument();
    expect(screen.getAllByText("Selvam").length).toBeGreaterThan(0);
    expect(screen.getByText("+91 98400 12345")).toBeInTheDocument();
  });

  it("brings the card back unchanged when the added words can't be read", async () => {
    extract.mockResolvedValueOnce({
      intent: "new_case",
      confidence: 0.9,
      source: "rules",
      ai_pending: false,
      new_case: {
        transcript: "Murugan versus Selvam.",
        petitioner: { value: "Murugan", status: "ok" },
        respondent: { value: "Selvam", status: "ok" },
      },
    });
    await ask("Murugan versus Selvam.");
    fireEvent.click(await screen.findByRole("button", { name: /Add by voice/ }));
    extract.mockRejectedValueOnce(new Error("Could not reach LAWTION to understand that"));
    fireEvent.change(await screen.findByLabelText("What to note or ask"), {
      target: { value: "Advance is paid." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Understand it" }));
    expect(await screen.findByRole("heading", { name: "New case" })).toBeInTheDocument();
    expect(screen.getAllByText("Selvam").length).toBeGreaterThan(0);
  });
});
