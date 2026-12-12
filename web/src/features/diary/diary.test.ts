import { format, isWeekend, parseISO } from "date-fns";
import { describe, expect, it } from "vitest";
import {
  buildAgenda,
  byNextDate,
  courtDay,
  type DiaryCase,
  dayLabel,
  demoDiary,
  greeting,
  groupByCourt,
  NO_MONEY,
  newCaseFrom,
  type ScheduledCase,
  searchCases,
} from "./diary";

// Sunday, 29 November 2026, evening, and the court days around it.
const SUNDAY = new Date(2026, 10, 29, 19, 30);
const MONDAY = new Date(2026, 10, 30, 19, 30);
const FRIDAY = new Date(2026, 11, 4, 19, 30);
const iso = (d: Date) => format(d, "yyyy-MM-dd");

describe("Today agenda", () => {
  it("keeps the demo diary current: one hearing today, the rest on the next court days", () => {
    expect(demoDiary(MONDAY).cases.map((c) => c.nextDate)).toEqual([
      "2026-11-30",
      "2026-12-01",
      "2026-12-01",
      "2026-12-02",
      "2026-12-03",
    ]);
  });

  it("never lists a demo hearing on a weekend", () => {
    // Sunday: nothing today, the first hearing on Monday.
    expect(demoDiary(SUNDAY).cases.map((c) => c.nextDate)).toEqual([
      "2026-11-30",
      "2026-12-01",
      "2026-12-01",
      "2026-12-02",
      "2026-12-03",
    ]);
    // Friday: the day after is Monday, not Saturday.
    expect(demoDiary(FRIDAY).cases.map((c) => c.nextDate)).toEqual([
      "2026-12-04",
      "2026-12-07",
      "2026-12-07",
      "2026-12-08",
      "2026-12-09",
    ]);
    for (const today of [SUNDAY, MONDAY, FRIDAY]) {
      const dates = demoDiary(today).cases.flatMap((c) => [
        c.nextDate,
        ...c.history.map((h) => h.date),
      ]);
      for (const d of dates) expect(isWeekend(parseISO(d ?? ""))).toBe(false);
    }
  });

  it("steps past hearings back to the Friday before a weekend", () => {
    expect(iso(courtDay(SUNDAY, -21))).toBe("2026-11-06");
    expect(iso(courtDay(MONDAY, -21))).toBe("2026-11-09");
  });

  it("splits today, the next day with hearings, and later, grouped by court hall", () => {
    const agenda = buildAgenda(demoDiary(MONDAY).cases, MONDAY);
    expect(agenda.today.map((g) => g.courtHall)).toEqual(["Hall 4"]);
    expect(agenda.next?.date.getDate()).toBe(1);
    expect(agenda.next?.groups.map((g) => `${g.courtName} ${g.courtHall}`)).toEqual([
      "Family Court, Chennai Hall 1",
      "Metropolitan Magistrate Court, Saidapet Court 7",
    ]);
    expect(agenda.later.map((c) => c.nextDate)).toEqual(["2026-12-02", "2026-12-03"]);
  });

  it("puts same-day hearings in the same hall together, halls in natural order", () => {
    const c = (id: string, hall: string): ScheduledCase => ({
      id,
      caseNumber: id,
      title: id,
      category: "",
      courtName: "City Civil Court",
      courtHall: hall,
      clientName: "",
      clientPhone: "",
      clientLanguage: "en",
      nextDate: "2026-11-29",
      item: null,
      purpose: "",
      history: [],
      ...NO_MONEY,
    });
    const groups = groupByCourt([c("a", "Hall 10"), c("b", "Hall 2"), c("c", "Hall 2")]);
    expect(groups.map((g) => [g.courtHall, g.cases.length])).toEqual([
      ["Hall 2", 2],
      ["Hall 10", 1],
    ]);
  });

  it("drops past hearings and anything beyond the week", () => {
    const old = { ...demoDiary(SUNDAY).cases[0], nextDate: "2026-11-01" } as DiaryCase;
    const far = { ...old, id: "far", nextDate: "2027-03-01" };
    expect(buildAgenda([old, far], SUNDAY)).toEqual({ today: [], next: null, later: [] });
  });

  it("labels days the way people say them", () => {
    expect(dayLabel(new Date(2026, 10, 30), SUNDAY)).toBe("Tomorrow");
    expect(dayLabel(new Date(2026, 11, 1), SUNDAY)).toBe("Tuesday");
    expect(greeting(SUNDAY)).toBe("Good evening.");
  });
});

describe("Cases search", () => {
  const cases = demoDiary(SUNDAY).cases;
  const titles = (q: string) => searchCases(cases, q).map((c) => c.title);

  it("finds a case however the number is typed", () => {
    expect(titles("412/2025")).toEqual(["Ramesh vs Suresh"]);
    expect(titles("os 412")).toEqual(["Ramesh vs Suresh"]);
    expect(titles("O.S. No. 412")).toEqual(["Ramesh vs Suresh"]);
  });

  it("finds by party, client, hall or category, every word must match", () => {
    expect(titles("ramesh")).toEqual(["Ramesh vs Suresh", "Ramesh vs Saravanan"]);
    expect(titles("hall 4 property")).toEqual(["Joseph vs Chennai Metro Housing"]);
    expect(titles("cheque")).toEqual(["Anita Sharma vs Bright Builders"]);
    expect(titles("nobody")).toEqual([]);
    expect(titles("  ")).toHaveLength(5);
  });

  it("builds a quick-added case from what the lawyer typed", () => {
    const c = newCaseFrom(
      {
        caseNumber: " O.S. No. 5 of 2026 ",
        petitioner: "Meena",
        respondent: "Arul",
        category: "",
        courtName: "City Civil Court, Chennai",
        courtHall: "Hall 3",
        clientName: "Meena Devi",
        clientPhone: "+91 98000 00009",
        clientLanguage: "ta",
        nextDate: null,
      },
      "new-1",
    );
    expect(c).toMatchObject({
      title: "Meena vs Arul",
      caseNumber: "O.S. No. 5 of 2026",
      clientPhone: "+919800000009",
    });
    expect([c, ...cases].sort(byNextDate).at(-1)?.id).toBe("new-1");
  });
});
