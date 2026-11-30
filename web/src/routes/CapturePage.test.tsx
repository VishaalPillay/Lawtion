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
import { CapturePage } from "./CapturePage";

// No signal: fetch can't connect, so it throws a TypeError.
const extract = vi.fn();
vi.mock("@/lib/api/queries", async (original) => ({
  ...(await original<typeof import("@/lib/api/queries")>()),
  useCapabilities: () => ({ data: undefined }),
  useExtractDraft: () => ({ mutateAsync: extract }),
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
    fireEvent.change(await screen.findByLabelText("Hearing update"), {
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
    extract.mockRejectedValue(new Error("Could not reach LAWTION to understand the update"));
    renderCapture();
    fireEvent.change(await screen.findByLabelText("Hearing update"), {
      target: { value: "Ramesh versus Suresh adjourned" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Understand it" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not reach LAWTION");
    expect(queueUpdate).not.toHaveBeenCalled();
  });

  it("keeps the words straight away when the phone says it's offline", async () => {
    const online = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    renderCapture();
    fireEvent.change(await screen.findByLabelText("Hearing update"), {
      target: { value: "Ramesh versus Suresh adjourned to 18 January" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Understand it" }));
    expect(await screen.findByRole("heading", { name: "Kept on this phone." })).toBeInTheDocument();
    expect(extract).not.toHaveBeenCalled();
    online.mockRestore();
  });
});
