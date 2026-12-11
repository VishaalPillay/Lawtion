import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  RouterProvider,
} from "@tanstack/react-router";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import { DEMO_IDS, demoDiary, diaryKey } from "@/features/diary/diary";
import { CaseDetailPage } from "./CaseDetailPage";
import { CasesPage } from "./CasesPage";

// The screens read the diary through TanStack Query; seed it with the fictional demo diary and
// stand in for the server: filing a case answers like POST /api/cases, any reload fails quietly.
const server = vi.hoisted(() => ({
  POST: vi.fn(async (_path: string, init: { body: Record<string, unknown> }) => ({
    data: {
      ...init.body,
      id: "00000000-0000-4000-8000-00000000f11e",
      title: `${init.body.petitioner} vs ${init.body.respondent}`,
      status: "active",
      next_purpose: null,
      last_outcome: null,
    },
    response: new Response(null, { status: 201 }),
  })),
  GET: vi.fn(async () => ({ data: undefined, response: new Response(null, { status: 503 }) })),
}));
vi.mock("@/lib/api/client", () => ({ api: server }));

// The demo diary dates itself from the device's today, and courts don't sit on weekends,
// so pin the clock to a weekday: Monday, 30 November 2026.
const TODAY = "Monday, 30 November 2026";
beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date(2026, 10, 30, 10, 0));
});
afterAll(() => vi.useRealTimers());

function renderAt(path: string, { loaded = true }: { loaded?: boolean } = {}) {
  const root = createRootRoute({ component: () => <Outlet /> });
  const routes = [
    createRoute({ getParentRoute: () => root, path: "/cases", component: CasesPage }),
    createRoute({ getParentRoute: () => root, path: "/cases/$caseId", component: CaseDetailPage }),
  ];
  const router = createRouter({
    routeTree: root.addChildren(routes),
    history: createMemoryHistory({ initialEntries: [path] }),
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  if (loaded) client.setQueryData(diaryKey(), demoDiary(new Date()));
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

describe("Cases", () => {
  it("deals every file into the deck, soonest first", async () => {
    renderAt("/cases");
    expect(await screen.findByText("5 files · fictional demo")).toBeInTheDocument();
    const shelf = screen.getByRole("region", { name: "Case files on the shelf" });
    const spines = within(shelf).getAllByRole("link");
    expect(spines).toHaveLength(5);
    expect(spines[0]).toHaveAccessibleName(
      `Ramesh vs Suresh, O.S. No. 412 of 2025, Today · ${TODAY}`,
    );
    expect(spines[0]).toHaveAttribute("href", `/cases/${DEMO_IDS.ramesh412}`);
  });

  it("shows each file as a card with its full date and last outcome", async () => {
    renderAt("/cases");
    const list = await screen.findByRole("list", { name: "Case files" });
    const first = within(list).getAllByRole("link")[0] as HTMLElement;
    expect(first).toHaveTextContent("O.S. 412/2025");
    expect(first).toHaveTextContent("Hall 4 · item 12 · for evidence");
    expect(first).toHaveTextContent("today");
    expect(first).toHaveTextContent(TODAY);
    expect(first).toHaveTextContent("Last outcome: Adjourned");
  });

  it("finds a case by number", async () => {
    renderAt("/cases");
    fireEvent.change(await screen.findByLabelText("Search cases"), {
      target: { value: "412/2025" },
    });
    expect(screen.getByText("1 file")).toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Case files on the shelf" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Ramesh vs Suresh/ })).toHaveAttribute(
      "href",
      `/cases/${DEMO_IDS.ramesh412}`,
    );
  });

  it("doesn't call the shelf empty while the diary is still loading", async () => {
    server.GET.mockImplementationOnce(() => new Promise(() => {})); // never answers
    renderAt("/cases", { loaded: false });
    expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.queryByText(/shelf is empty/i)).not.toBeInTheDocument();
  });

  it("says plainly when nothing matches", async () => {
    renderAt("/cases");
    fireEvent.change(await screen.findByLabelText("Search cases"), { target: { value: "zzz" } });
    expect(screen.getByText(/No case matches “zzz”/)).toBeInTheDocument();
  });

  it("quick-adds a case and opens it", async () => {
    const router = renderAt("/cases");
    fireEvent.click(await screen.findByRole("button", { name: "File a case" }));
    const sheet = screen.getByRole("dialog", { name: "File a case" });
    const add = within(sheet).getByRole("button", { name: "Add case" });
    expect(add).toBeDisabled();
    fireEvent.change(within(sheet).getByLabelText("Case number"), {
      target: { value: "O.S. No. 5 of 2026" },
    });
    fireEvent.change(within(sheet).getByLabelText("Petitioner"), { target: { value: "Meena" } });
    fireEvent.change(within(sheet).getByLabelText("Respondent"), { target: { value: "Arul" } });
    fireEvent.click(add);
    expect(await screen.findByRole("heading", { name: "Meena vs Arul" })).toBeInTheDocument();
    expect(router.state.location.pathname).toMatch(/^\/cases\/.+/);
    expect(screen.getByText("No date listed")).toBeInTheDocument();
  });
});

describe("Case detail", () => {
  it("leads with the next hearing and the way to record it", async () => {
    renderAt(`/cases/${DEMO_IDS.ramesh412}`);
    expect(await screen.findByRole("heading", { name: "Ramesh vs Suresh" })).toBeInTheDocument();
    expect(screen.getByText("Next hearing · Today")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Record today's update/ })).toHaveAttribute(
      "href",
      `/capture?case=${DEMO_IDS.ramesh412}`,
    );
  });

  it("shows the client, open tasks and the hearing history", async () => {
    renderAt(`/cases/${DEMO_IDS.ramesh412}`);
    expect(await screen.findByText("Ramesh Kumar")).toBeInTheDocument();
    expect(screen.getByText("+91 98000 00001 · Updates in Tamil")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Call Ramesh Kumar" })).toHaveAttribute(
      "href",
      "tel:+919800000001",
    );
    expect(screen.getByRole("checkbox", { name: /Bring the rent receipts/ })).not.toBeChecked();
    expect(
      screen.getByText("Court directed: Petitioner to file proof affidavit"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Update shared with client")).toHaveLength(2);
  });

  it("handles a case that is not in the diary", async () => {
    renderAt("/cases/unknown");
    expect(await screen.findByRole("heading", { name: "Case not found" })).toBeInTheDocument();
  });
});
