import { describe, expect, it } from "vitest";
import {
  longDate,
  reviewReducer,
  saveBlockers,
  toConfirmed,
  toReview,
  withChosenCase,
} from "./draft";
import { SAMPLE_DRAFT } from "./sampleDraft";

const base = () => toReview(SAMPLE_DRAFT);

describe("confirm-card draft", () => {
  it("shows dates in full with weekday and year", () => {
    expect(longDate("2027-01-18")).toBe("Monday, 18 January 2027");
  });

  it("lets a complete, matched draft be saved", () => {
    expect(saveBlockers(base())).toEqual([]);
  });

  it("blocks saving until the case, outcome and next date are settled", () => {
    const empty = toReview({
      transcript: "something happened",
      input_language: "en",
      hearing_date: "2026-11-30",
      extraction_source: "rules",
    });
    expect(saveBlockers(empty)).toEqual([
      "Choose which case this is.",
      "Pick the outcome.",
      "Add the next date.",
    ]);
  });

  it("never lets an ambiguous next date through", () => {
    const d = base();
    const ambiguous = { ...d, nextDate: { ...d.nextDate, status: "ambiguous" as const } };
    expect(saveBlockers(ambiguous)).toContain("The next date is unclear. Set it.");
  });

  it("does not ask for a next date once the case is disposed", () => {
    let d = toReview({ ...SAMPLE_DRAFT, next_date: { status: "missing" } });
    expect(saveBlockers(d)).toContain("Add the next date.");
    d = reviewReducer(d, { type: "outcome", value: "disposed" });
    expect(saveBlockers(d)).toEqual([]);
    expect(toConfirmed(d).next_date).toBeNull();
  });

  it("records every correction for the audit trail and clears stale evidence", () => {
    let d = base();
    d = reviewReducer(d, { type: "nextDate", value: "2027-01-19" });
    expect(d.nextDate).toMatchObject({ value: "2027-01-19", status: "ok", evidence: null });
    const taskId = d.tasks[0]?.id ?? "";
    d = reviewReducer(d, {
      type: "task",
      id: taskId,
      description: "Bring ID proof",
      owner: "client",
    });
    expect(d.corrections.map((c) => c.field)).toEqual(["next_date", "tasks"]);
    expect(d.corrections[0]).toMatchObject({ from: "2027-01-18", to: "2027-01-19" });
  });

  it("adds and removes directions and tasks", () => {
    let d = base();
    d = reviewReducer(d, { type: "addDirection", value: "  Petitioner to file reply  " });
    expect(d.directions.at(-1)?.value).toBe("Petitioner to file reply");
    d = reviewReducer(d, { type: "removeDirection", id: d.directions[0]?.id ?? "" });
    expect(d.directions).toHaveLength(1);
    d = reviewReducer(d, { type: "addTask", description: "Collect fee", owner: "lawyer" });
    expect(d.tasks).toHaveLength(3);
    expect(toConfirmed(d).tasks.at(-1)).toEqual({ owner: "lawyer", description: "Collect fee" });
  });
});

describe("recording from a hearing on Today", () => {
  const chosen = { id: "case-1", caseNumber: "O.S. No. 412 of 2025", title: "Ramesh vs Suresh" };
  const bare = {
    transcript: "adjourned",
    input_language: "en" as const,
    hearing_date: "2026-11-29",
    extraction_source: "rules" as const,
  };

  it("uses the case the lawyer tapped when the extractor matched none", () => {
    const d = toReview(withChosenCase(bare, chosen));
    expect(d.caseMatch.caseId).toBe("case-1");
    expect(saveBlockers(d)).not.toContain("Choose which case this is.");
  });

  it("never overrides a case the extractor did match", () => {
    expect(withChosenCase(SAMPLE_DRAFT, chosen)).toBe(SAMPLE_DRAFT);
  });
});
