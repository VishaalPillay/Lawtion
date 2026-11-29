import { describe, expect, it } from "vitest";
import { causeListDate, hearingDateLine, outcomeStamp, shortCaseNo, stampDay } from "./format";

const SUNDAY = new Date(2026, 10, 29, 9, 0);

describe("court formatting", () => {
  it("shortens case numbers for file tabs and spines", () => {
    expect(shortCaseNo("O.S. No. 412 of 2025")).toBe("O.S. 412/2025");
    expect(shortCaseNo("H.M.O.P. No. 156 of 2025", true)).toBe("HMOP.156/25");
    expect(shortCaseNo("O.S. No. 412 of 2025", true)).toBe("O.S.412/25");
    expect(shortCaseNo("C.C. No. 2031 of 2025", true)).toBe("C.C.2031/25");
    expect(shortCaseNo("Writ petition 77")).toBe("Writ petition 77");
  });

  it("stamps a hearing with the day it falls on", () => {
    expect(stampDay("2026-11-29", SUNDAY)).toBe("TODAY");
    expect(stampDay("2026-11-30", SUNDAY)).toBe("TOMORROW");
    expect(stampDay("2026-12-01", SUNDAY)).toBe("TUE");
  });

  it("dates a cause list the way it is printed", () => {
    expect(causeListDate("2026-11-29")).toBe("29·11·2026");
  });

  it("stamps the last outcome, or Filed before any hearing", () => {
    expect(outcomeStamp("adjourned")).toBe("Adjourned");
    expect(outcomeStamp("order_reserved")).toBe("Reserved");
    expect(outcomeStamp(undefined)).toBe("Filed");
  });

  it("writes hearing dates in full, with today and tomorrow called out", () => {
    expect(hearingDateLine("2026-11-29", SUNDAY)).toBe("Today · Sunday, 29 November 2026");
    expect(hearingDateLine("2026-11-30", SUNDAY)).toBe("Tomorrow · Monday, 30 November 2026");
    expect(hearingDateLine("2026-12-02", SUNDAY)).toBe("Wednesday, 2 December 2026");
    expect(hearingDateLine("2026-11-20", SUNDAY)).toBe("Last listed Friday, 20 November 2026");
    expect(hearingDateLine(null, SUNDAY)).toBe("No date listed");
  });
});
