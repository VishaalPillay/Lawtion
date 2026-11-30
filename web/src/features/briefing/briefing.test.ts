import { format } from "date-fns";
import { describe, expect, it } from "vitest";
import { briefingScript, nextCourtDay, speakable } from "./briefing";
import { SAMPLE_BRIEFING } from "./sample";

const day = (d: Date) => format(d, "EEEE, d MMMM yyyy");

describe("briefing", () => {
  it("briefs the next day court sits: tomorrow, or Monday after a Friday or the weekend", () => {
    expect(day(nextCourtDay(new Date(2026, 10, 30, 19)))).toBe("Tuesday, 1 December 2026");
    expect(day(nextCourtDay(new Date(2026, 11, 4, 19)))).toBe("Monday, 7 December 2026");
    expect(day(nextCourtDay(new Date(2026, 10, 29, 9)))).toBe("Monday, 30 November 2026");
  });

  it("says case titles and numbers the way a person does", () => {
    expect(speakable("Ramesh vs Suresh, O.S. No. 412 of 2025")).toBe(
      "Ramesh versus Suresh, O.S. number 412 of 2025",
    );
  });

  it("reads the date in full, then each hall and its hearings, from the diary only", () => {
    expect(briefingScript(SAMPLE_BRIEFING).map((l) => l.text)).toEqual([
      "Monday, 30 November 2026. 3 hearings, in 2 halls.",
      "In Hall 4, II Additional District Court, Chennai.",
      "Ramesh versus Suresh, O.S. number 412 of 2025, for evidence. Client: Ramesh Kumar. 2 open tasks.",
      "Ramesh versus Saravanan, O.S. number 88 of 2024.",
      "In Court 7, Metropolitan Magistrate Court, Saidapet.",
      "Anita Sharma versus Bright Builders, C.C. number 2031 of 2025, for cross-examination. Client: Anita Sharma. One open task.",
      "That's the board.",
    ]);
  });

  it("says plainly when nothing is listed", () => {
    expect(briefingScript({ for_date: "2026-12-05", total: 0, halls: [] })).toEqual([
      { key: "intro", text: "Saturday, 5 December 2026. Nothing is listed." },
    ]);
  });
});
