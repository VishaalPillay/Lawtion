import {
  createMemoryHistory,
  createRootRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DEMO_IDS, type Diary, demoDiary } from "@/features/diary/diary";
import type { OutboxItem } from "@/lib/offline/db";
import { courtDays } from "./courtDays";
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
  const rootRoute = createRootRoute({
    component: () => <TodayView diary={diary} now={now} {...extra} />,
  });
  const router = createRouter({
    routeTree: rootRoute,
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  render(<RouterProvider router={router} />);
  await screen.findByRole("heading", { level: 1 });
  return router;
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
      screen.getAllByRole("link", {
        name: "Ramesh vs Suresh, O.S. No. 412 of 2025, Monday, 30 November 2026, Hall 4, item 12",
      })[0],
    ).toHaveAttribute("href", `/cases/${DEMO_IDS.ramesh412}`);
  });

  it("starts listening on the next screen from a tap on the glass mic", async () => {
    const router = await renderToday(withoutToday(demoDiary(NOW)));
    fireEvent.click(
      screen.getByRole("button", { name: "Record an update: tap the mic and speak" }),
    );
    await waitFor(() => expect(router.state.location.pathname).toBe("/capture"));
    expect(router.state.location.search).toEqual({ listen: true });
  });

  it("brings today's case along when there is only one", async () => {
    const router = await renderToday();
    fireEvent.click(
      screen.getByRole("button", { name: "Record an update: tap the mic and speak" }),
    );
    await waitFor(() => expect(router.state.location.pathname).toBe("/capture"));
    expect(router.state.location.search).toEqual({ case: DEMO_IDS.ramesh412, listen: true });
  });

  it("says when the next one is when nothing is listed today", async () => {
    await renderToday(withoutToday(demoDiary(NOW)));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("2 hearings tomorrow.");
    expect(screen.getByText(/1 more that day/)).toBeInTheDocument();
    // On the stage, and again on the cause list, which opens on that day.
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
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("5 hearings in 3 days.");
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
    // On the stage, and again on the cause list, which opens on that day.
    expect(
      screen.getAllByRole("link", { name: /^Ramesh vs Suresh, .*Monday, 30 November 2026/ }),
    ).toHaveLength(2);
  });
});

describe("Today, the court board", () => {
  const days = () => screen.getByRole("group", { name: "Court days" });
  const sheet = (date: string) => screen.getByRole("region", { name: `Cause list for ${date}` });

  it("offers only the days the cases are listed on, with how many", async () => {
    await renderToday();
    expect(
      within(days())
        .getAllByRole("button")
        .map((b) => b.getAttribute("aria-label")),
    ).toEqual([
      "Monday, 30 November 2026, today, 1 hearing",
      "Tuesday, 1 December 2026, tomorrow, 2 hearings",
      "Wednesday, 2 December 2026, in 2 days, 1 hearing",
      "Thursday, 3 December 2026, in 3 days, 1 hearing",
    ]);
  });

  it("opens on today's list, each case ready to record", async () => {
    await renderToday();
    const list = sheet("Monday, 30 November 2026");
    expect(list).toHaveTextContent("O.S. No. 412 of 2025 · for evidence");
    expect(
      within(list).getByRole("link", { name: "Record the update for Ramesh vs Suresh" }),
    ).toHaveAttribute("href", `/capture?case=${DEMO_IDS.ramesh412}&listen=true`);
  });

  it("puts up another day's list when it is tapped, every case on it", async () => {
    await renderToday();
    fireEvent.click(screen.getByRole("button", { name: /^Tuesday, 1 December 2026/ }));
    const list = sheet("Tuesday, 1 December 2026");
    expect(within(list).getByText("2 hearings tomorrow")).toBeInTheDocument();
    expect(within(list).getByRole("region", { name: "Court 7" })).toHaveTextContent(
      "Anita Sharma vs Bright Builders",
    );
    expect(within(list).getByRole("region", { name: "Hall 1" })).toHaveTextContent(
      "Lakshmi vs Karthik",
    );
    // Recording is only offered from today's hearings.
    expect(screen.queryByRole("link", { name: /Record the update for/ })).not.toBeInTheDocument();
  });

  it("steps from court day to court day, however far apart", async () => {
    const diary = demoDiary(NOW);
    await renderToday({
      ...diary,
      cases: diary.cases.map((c) =>
        c.id === DEMO_IDS.ramesh412 ? c : { ...c, nextDate: "2027-01-18" },
      ),
    });
    expect(screen.getByRole("button", { name: "Previous court day" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Next court day" }));
    expect(sheet("Monday, 18 January 2027")).toHaveTextContent("4 hearings in 49 days");
    expect(screen.getByRole("button", { name: "Next court day" })).toBeDisabled();
  });

  it("has no to-do list, only a note of what is open on a case", async () => {
    await renderToday();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /to do before Ramesh vs Suresh/ })).toHaveAttribute(
      "href",
      "/tasks",
    );
    expect(screen.getByRole("link", { name: "4 things to do across your cases" })).toHaveAttribute(
      "href",
      "/tasks",
    );
  });

  it("says so when nothing is listed", async () => {
    const diary = demoDiary(NOW);
    await renderToday({ ...diary, cases: diary.cases.map((c) => ({ ...c, nextDate: null })) });
    expect(sheet("Monday, 30 November 2026")).toHaveTextContent("Nothing listed today.");
    expect(screen.queryByRole("link", { name: /read aloud/ })).not.toBeInTheDocument();
  });
});

describe("courtDays", () => {
  const [base] = demoDiary(NOW).cases;
  const listed = (title: string, nextDate: string | null, courtHall: string, item: number | null) =>
    // biome-ignore lint/style/noNonNullAssertion: the demo always has cases.
    ({ ...base!, id: title, title, nextDate, courtHall, courtName: "", item });

  it("groups a busy day by hall, in item order, with unknown halls and items last", () => {
    const [, day] = courtDays(
      [
        listed("no hall", "2026-12-01", "", null),
        listed("hall 10", "2026-12-01", "Hall 10", 1),
        listed("no item", "2026-12-01", "Hall 2", null),
        listed("item 9", "2026-12-01", "Hall 2", 9),
        listed("item 3", "2026-12-01", "Hall 2", 3),
      ],
      NOW,
    );
    expect(day?.count).toBe(5);
    expect(day?.halls.map((h) => [h.hall, h.cases.map((c) => c.title)])).toEqual([
      ["Hall 2", ["item 3", "item 9", "no item"]],
      ["Hall 10", ["hall 10"]],
      ["", ["no hall"]],
    ]);
  });

  it("always has today, and leaves out past dates and cases with none", () => {
    const days = courtDays(
      [listed("past", "2026-11-02", "Hall 1", 1), listed("none", null, "Hall 1", 1)],
      NOW,
    );
    expect(days).toHaveLength(1);
    expect(days[0]).toMatchObject({ iso: "2026-11-30", inDays: 0, count: 0 });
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
