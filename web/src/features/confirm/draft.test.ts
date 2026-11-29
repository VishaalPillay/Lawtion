import { describe, expect, it } from "vitest";
import {
  caseConflict,
  longDate,
  reviewReducer,
  saveBlockers,
  toConfirmed,
  toHearingDraft,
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
  const other = { id: "case-9", caseNumber: "H.M.O.P. No. 156 of 2025", title: "Lakshmi vs Muthu" };
  const bare = {
    transcript: "adjourned",
    input_language: "en" as const,
    hearing_date: "2026-11-29",
    extraction_source: "rules" as const,
  };

  it("uses the case the lawyer tapped when the update names none", () => {
    const d = toReview(withChosenCase(bare, chosen));
    expect(d.caseMatch.caseId).toBe("case-1");
    expect(saveBlockers(d)).not.toContain("Choose which case this is.");
    expect(caseConflict(withChosenCase(bare, chosen), chosen.id)).toBeNull();
  });

  it("changes nothing when the update names the case that was tapped", () => {
    const tapped = { ...chosen, id: SAMPLE_DRAFT.case_match?.case_id ?? "" };
    expect(withChosenCase(SAMPLE_DRAFT, tapped)).toBe(SAMPLE_DRAFT);
  });

  it("asks, never picks, when the update names a different case", () => {
    const draft = withChosenCase(SAMPLE_DRAFT, other);
    const d = toReview(draft);
    expect(d.caseMatch.caseId).toBeNull();
    expect(d.caseMatch.status).toBe("ambiguous");
    expect(d.caseMatch.candidates.map((c) => c.title)).toEqual([
      "Lakshmi vs Muthu",
      "Ramesh vs Suresh",
    ]);
    expect(saveBlockers(d)).toContain("Choose which case this is.");
    expect(caseConflict(draft, other.id)?.title).toBe("Ramesh vs Suresh");
  });

  it("lets the tap settle an update that could be several cases, keeping the others", () => {
    const several = {
      ...bare,
      case_match: {
        status: "ambiguous" as const,
        candidates: [
          {
            case_id: "case-2",
            case_number: "O.S. No. 88 of 2024",
            title: "Ramesh vs Saravanan",
            score: 0.6,
          },
          { case_id: "case-1", case_number: chosen.caseNumber, title: chosen.title, score: 0.58 },
        ],
      },
    };
    const draft = withChosenCase(several, chosen);
    const d = toReview(draft);
    expect(d.caseMatch.caseId).toBe("case-1");
    expect(d.caseMatch.candidates.map((c) => c.case_id)).toEqual(["case-1", "case-2"]);
    expect(caseConflict(draft, chosen.id)).toBeNull();
  });
});

describe("voice corrections", () => {
  const fifteenth = {
    ...SAMPLE_DRAFT,
    next_date: {
      value: "2027-01-15",
      status: "inferred" as const,
      evidence: "change the date to 15 January",
      note: "Year not said; assumed 2027.",
    },
    next_purpose: { value: "Something the server should not touch", status: "ok" as const },
  };

  it("sends the card as it stands, the lawyer's edits included", () => {
    const edited = reviewReducer(base(), { type: "outcome", value: "heard" });
    const sent = toHearingDraft(edited);
    expect(sent.outcome).toEqual({ value: "heard", status: "ok", evidence: null, note: null });
    expect(sent.next_date?.value).toBe("2027-01-18");
    expect(sent.tasks).toHaveLength(SAMPLE_DRAFT.tasks?.length ?? 0);
    expect(toReview(sent).tasks.map((t) => t.description)).toEqual(
      base().tasks.map((t) => t.description),
    );
  });

  it("takes only the fields the server changed, keeps its honesty status, and audits it", () => {
    const edited = reviewReducer(base(), { type: "outcome", value: "heard" });
    const fixed = reviewReducer(edited, {
      type: "voice",
      result: fifteenth,
      changed: ["next_date"],
    });
    expect(fixed.nextDate.value).toBe("2027-01-15");
    expect(fixed.nextDate.status).toBe("inferred");
    expect(fixed.outcome.value).toBe("heard");
    expect(fixed.purpose.value).toBe(edited.purpose.value);
    expect(fixed.corrections.at(-1)).toMatchObject({
      field: "next_date",
      from: "2027-01-18",
      to: "2027-01-15",
    });
  });

  it("undoes a voice correction exactly", () => {
    const before = base();
    const fixed = reviewReducer(before, {
      type: "voice",
      result: fifteenth,
      changed: ["next_date"],
    });
    expect(reviewReducer(fixed, { type: "restore", draft: before })).toBe(before);
  });
});
