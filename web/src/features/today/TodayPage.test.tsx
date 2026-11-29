import {
  createMemoryHistory,
  createRootRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DEMO_IDS, type Diary, demoDiary } from "@/features/diary/diary";
import type { OutboxItem } from "@/lib/offline/db";
import { TodayView } from "./TodayPage";

const KEPT: OutboxItem = {
  id: "kept-1",
  createdAt: "2026-11-30T05:40:00.000Z",
  kind: "text",
  text: "Ramesh versus Suresh adjourned to 18 January",
  language: "en",
  caseId: DEMO_IDS.ramesh412,
  status: "pending",
};

// Sunday, 29 November 2026, evening.
// Monday, 30 November 2026, evening: a court day.
const NOW = new Date(2026, 10, 30, 19, 30);
const SUNDAY = new Date(2026, 10, 29, 19, 30);

async function renderToday(
  diary: Diary = demoDiary(NOW),
  now = NOW,
  extra: { waiting?: OutboxItem[]; online?: boolean } = {},
) {
  const rootRoute = createRootRoute({
    component: () => <TodayView diary={diary} now={now} {...extra} />,
  });
  const router = createRouter({
    routeTree: rootRoute,
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  render(<RouterProvider router={router} />);
  await screen.findByRole("heading", { level: 1 });
}

describe("Today", () => {
  it("calls court in session, says where, and says it is a demo", async () => {
    await renderToday();
    expect(screen.getByRole("heading", { name: "Court's in session." })).toBeInTheDocument();
    expect(
      screen.getByText("One hearing today: Hall 4, item 12. Record it the moment you walk out."),
    ).toBeInTheDocument();
    expect(screen.getByText("Demo diary. The cases are fictional.")).toBeInTheDocument();
    expect(screen.getByRole("banner")).toHaveTextContent("Monday, 30 November 2026");
  });

  it("pins the cause list with only the lawyer's own matter readable", async () => {
    await renderToday();
    const board = screen.getByRole("region", { name: "Cause list, pinned on the notice board" });
    expect(within(board).getByText("30·11·2026 · HALL 4")).toBeInTheDocument();
    expect(within(board).getAllByRole("listitem")).toHaveLength(1);
    expect(within(board).getByText("O.S. 412/2025 · RAMESH VS SURESH")).toBeInTheDocument();
    expect(within(board).getByRole("link", { name: /Ball's in your court: 3/ })).toHaveAttribute(
      "href",
      "/tasks",
    );
  });

  it("issues a ticket per hearing this week, each with its full date", async () => {
    await renderToday();
    const tickets = within(screen.getByRole("region", { name: "Your tickets" })).getAllByRole(
      "article",
    );
    expect(tickets).toHaveLength(5);
    expect(within(tickets[0] as HTMLElement).getByText("Monday, 30 November 2026")).toBeVisible();
    expect(within(tickets[1] as HTMLElement).getByText("Tuesday, 1 December 2026")).toBeVisible();
  });

  it("offers recording only for today's hearings, with the case already chosen", async () => {
    await renderToday();
    const record = screen.getAllByRole("link", { name: /Record the update for/ });
    expect(record).toHaveLength(1);
    expect(record[0]).toHaveAccessibleName("Record the update for Ramesh vs Suresh");
    expect(record[0]?.getAttribute("href")).toBe(`/capture?case=${DEMO_IDS.ramesh412}`);
  });

  it("offers the next court day's briefing", async () => {
    await renderToday();
    expect(screen.getByRole("link", { name: "Hear tomorrow's board" })).toHaveAttribute(
      "href",
      "/briefing",
    );
  });

  it("opens a case from its ticket", async () => {
    await renderToday();
    expect(
      screen.getByRole("link", { name: /^Ramesh vs Suresh, O.S. No. 412 of 2025/ }),
    ).toHaveAttribute("href", `/cases/${DEMO_IDS.ramesh412}`);
  });

  it("says court is out when nothing is listed today", async () => {
    const diary = demoDiary(NOW);
    await renderToday({
      ...diary,
      cases: diary.cases.filter((c) => c.id !== DEMO_IDS.ramesh412),
    });
    expect(screen.getByRole("heading", { name: "Court's out today." })).toBeInTheDocument();
    expect(
      screen.getByText(/^Nothing listed today. Next up Tuesday, 1 December 2026/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Record the update for/ })).not.toBeInTheDocument();
  });

  it("keeps court out on a Sunday: the demo's first hearing is Monday", async () => {
    await renderToday(demoDiary(SUNDAY), SUNDAY);
    expect(screen.getByRole("heading", { name: "Court's out today." })).toBeInTheDocument();
    expect(
      screen.getByText(/^Nothing listed today. Next up Monday, 30 November 2026/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Record the update for/ })).not.toBeInTheDocument();
  });

  it("lists updates kept on the phone, and opens the first to check when online", async () => {
    await renderToday(demoDiary(NOW), NOW, { waiting: [KEPT, { ...KEPT, id: "kept-2" }] });
    const slip = screen.getByRole("region", { name: "Updates waiting on this phone" });
    expect(within(slip).getByText("2 updates waiting on this phone")).toBeInTheDocument();
    expect(within(slip).getByRole("link", { name: "Check now" })).toHaveAttribute(
      "href",
      `/capture?outbox=kept-1&case=${DEMO_IDS.ramesh412}`,
    );
  });

  it("offline, says the updates are safe and shows the diary as it was last saved", async () => {
    await renderToday({ ...demoDiary(NOW), savedAt: "2026-11-30T04:11:00.000Z" }, NOW, {
      waiting: [KEPT],
      online: false,
    });
    const slip = screen.getByRole("region", { name: "Updates waiting on this phone" });
    expect(within(slip).getByText(/It's safe here/)).toBeInTheDocument();
    expect(within(slip).queryByRole("link")).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      /^Offline\. Showing your diary as it was at/,
    );
  });
});
