import {
  createMemoryHistory,
  createRootRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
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

// Monday, 30 November 2026, evening: a court day. The demo lists Ramesh vs Suresh today,
// two hearings on Tuesday, one on Wednesday and one on Thursday.
const NOW = new Date(2026, 10, 30, 19, 30);
// Sunday, 29 November 2026, evening: the demo's first hearing is Monday.
const SUNDAY = new Date(2026, 10, 29, 19, 30);

async function renderToday(
  diary: Diary = demoDiary(NOW),
  now = NOW,
  extra: { waiting?: OutboxItem[]; online?: boolean } = {},
) {
  const onToggleTask = vi.fn();
  const rootRoute = createRootRoute({
    component: () => <TodayView diary={diary} now={now} onToggleTask={onToggleTask} {...extra} />,
  });
  const router = createRouter({
    routeTree: rootRoute,
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  render(<RouterProvider router={router} />);
  await screen.findByRole("heading", { level: 1 });
  return { onToggleTask };
}

const withoutToday = (diary: Diary): Diary => ({
  ...diary,
  cases: diary.cases.filter((c) => c.id !== DEMO_IDS.ramesh412),
});

describe("Today, the top: when the next hearing is", () => {
  it("says the hearing is today and sets it like the hall's board", async () => {
    await renderToday();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("your hearing is today.");
    expect(
      screen.getByRole("link", {
        name: "Ramesh vs Suresh, O.S. No. 412 of 2025, Monday, 30 November 2026, Hall 4, item 12",
      }),
    ).toHaveAttribute("href", `/cases/${DEMO_IDS.ramesh412}`);
  });

  it("makes the glass mic the record button", async () => {
    await renderToday();
    expect(
      screen.getByRole("button", { name: "Record an update: tap the mic and speak" }),
    ).toBeInTheDocument();
  });

  it("says when the next one is when nothing is listed today", async () => {
    await renderToday(withoutToday(demoDiary(NOW)));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("next hearing tomorrow.");
    // On the board, and again under the week strip, which opens on that day.
    expect(
      screen.getAllByRole("link", {
        name: /^Anita Sharma vs Bright Builders, .*Tuesday, 1 December 2026/,
      }),
    ).toHaveLength(2);
    expect(screen.queryByRole("link", { name: /Record the update for/ })).not.toBeInTheDocument();
  });

  it("counts the days to a later hearing", async () => {
    const diary = demoDiary(NOW);
    await renderToday({
      ...diary,
      cases: diary.cases.map((c) => ({ ...c, nextDate: c.nextDate ? "2026-12-03" : null })),
    });
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("next hearing in 3 days.");
  });

  it("says plainly when no hearing is listed", async () => {
    const diary = demoDiary(NOW);
    await renderToday({ ...diary, cases: diary.cases.map((c) => ({ ...c, nextDate: null })) });
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("no hearings listed.");
    expect(screen.getByRole("link", { name: /Your diary is clear/ })).toHaveAttribute(
      "href",
      "/cases",
    );
  });

  it("on a Sunday, points to Monday's hearing", async () => {
    await renderToday(demoDiary(SUNDAY), SUNDAY);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("next hearing tomorrow.");
    // On the board, and again under the week strip, which opens on that day.
    expect(
      screen.getAllByRole("link", { name: /^Ramesh vs Suresh, .*Monday, 30 November 2026/ }),
    ).toHaveLength(2);
  });
});

describe("Today, the week strip", () => {
  it("opens on today, with today's hearing ready to record", async () => {
    await renderToday();
    const days = screen.getByRole("group", { name: "Days of the week" });
    expect(within(days).getAllByRole("button")).toHaveLength(7);
    expect(
      within(days).getByRole("button", { name: "Monday, 30 November 2026, today, 1 hearing" }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(
      within(days).getByRole("button", { name: "Tuesday, 1 December 2026, 2 hearings" }),
    ).toHaveAttribute("aria-pressed", "false");

    const card = screen.getByRole("article", { name: "Ramesh vs Suresh, today" });
    expect(card).toHaveTextContent("O.S. No. 412 of 2025 · for evidence");
    expect(card).toHaveTextContent("Monday, 30 November 2026");
    expect(
      within(card).getByRole("link", { name: "Record the update for Ramesh vs Suresh" }),
    ).toHaveAttribute("href", `/capture?case=${DEMO_IDS.ramesh412}`);
  });

  it("shows a day's hearings when it is tapped, each with its full date", async () => {
    await renderToday();
    fireEvent.click(screen.getByRole("button", { name: "Tuesday, 1 December 2026, 2 hearings" }));
    expect(
      screen.getByText("Tuesday, 1 December 2026 · tomorrow · 2 hearings"),
    ).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Hearings on Tuesday, 1 December 2026" });
    const links = within(list).getAllByRole("link");
    expect(links).toHaveLength(2);
    expect(links[0]).toHaveAccessibleName(
      /^Anita Sharma vs Bright Builders, .*Tuesday, 1 December 2026/,
    );
    // Recording is only offered from today's hearings.
    expect(screen.queryByRole("link", { name: /Record the update for/ })).not.toBeInTheDocument();
  });

  it("never goes back before this week, and says when a week is empty", async () => {
    await renderToday();
    expect(screen.getByRole("button", { name: "Previous week" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Next week" }));
    expect(screen.getByText("Monday, 7 December 2026")).toBeInTheDocument();
    expect(screen.getByText("Nothing listed.")).toBeInTheDocument();
  });

  it("from an empty week, jumps to the next hearing", async () => {
    const diary = demoDiary(NOW);
    await renderToday({
      ...diary,
      cases: diary.cases.map((c) => ({ ...c, nextDate: c.nextDate ? "2026-12-21" : null })),
    });
    // It opens on that hearing's week; one back is empty and offers the way forward.
    fireEvent.click(screen.getByRole("button", { name: "Previous week" }));
    fireEvent.click(screen.getByRole("button", { name: "Next hearing: Monday, 21 December 2026" }));
    expect(
      screen.getByRole("button", { name: /^Monday, 21 December 2026, 5 hearings$/ }),
    ).toHaveAttribute("aria-pressed", "true");
  });
});

describe("Today, things to do", () => {
  it("lists the open tasks by who has to act, under each case's hearing", async () => {
    await renderToday();
    expect(screen.getByText("4 open")).toBeInTheDocument();
    const you = screen.getByRole("list", { name: "You" });
    expect(within(you).getAllByRole("checkbox")).toHaveLength(2);
    expect(you).toHaveTextContent("Prepare the cross-examination");
    expect(you).toHaveTextContent("Anita Sharma vs Bright Builders · hearing tomorrow");
    expect(you).toHaveTextContent("Ramesh vs Suresh · hearing today");
    expect(screen.getByRole("list", { name: "Your client" })).toHaveTextContent(
      "Bring the rent receipts",
    );
    expect(screen.getByRole("list", { name: "The other side" })).toHaveTextContent(
      "File the counter affidavit",
    );
    // Done ones stay on the Tasks page.
    expect(screen.queryByText("Bring the society's allotment letter")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /All tasks/ })).toHaveAttribute("href", "/tasks");
  });

  it("ticks a task off with one tap", async () => {
    const { onToggleTask } = await renderToday();
    fireEvent.click(screen.getByRole("checkbox", { name: "Bring the rent receipts" }));
    expect(onToggleTask).toHaveBeenCalledWith("demo-task-1");
  });

  it("says so when everything is done", async () => {
    const diary = demoDiary(NOW);
    await renderToday({ ...diary, tasks: diary.tasks.map((t) => ({ ...t, done: true })) });
    expect(screen.getByText("Nothing to do. Every task is ticked off.")).toBeInTheDocument();
  });
});

describe("Today, the rest", () => {
  it("offers the next court day's hearings read aloud", async () => {
    await renderToday();
    expect(
      screen.getByRole("link", { name: "Hear tomorrow's hearings read aloud" }),
    ).toHaveAttribute("href", "/briefing");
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
