import { describe, expect, it } from "vitest";
import {
  applyCorrection,
  caseConflict,
  flagField,
  longDate,
  openFlags,
  reviewReducer,
  saveBlockers,
  toConfirmed,
  toDraft,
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

describe("applying a spoken correction", () => {
  it("applies only the fields the server says changed, and highlights them", () => {
    const d = base();
    const sent = toDraft(d);
    const next = applyCorrection(d, sent, {
      understood: true,
      changed: ["next_date"],
      draft: {
        ...sent,
        next_date: { value: "2026-12-07", status: "ok", evidence: "no, next date is Monday" },
        // The server's copy differs here too, but it didn't list it: the card must not move.
        next_purpose: { value: "Arguments", status: "ok", evidence: "x" },
      },
    });
    expect(next.nextDate).toEqual({
      value: "2026-12-07",
      status: "ok",
      evidence: "no, next date is Monday",
      note: null,
    });
    expect(next.purpose).toEqual(d.purpose);
    expect(next.amended).toEqual(["nextDate"]);
    expect(next.corrections).toEqual([
      expect.objectContaining({ field: "next_date", from: "2027-01-18", to: "2026-12-07" }),
    ]);
    expect(saveBlockers(next)).toEqual([]);
  });

  it("leaves the draft alone when the correction wasn't understood", () => {
    const d = base();
    const sent = toDraft(d);
    const next = applyCorrection(d, sent, {
      understood: false,
      changed: [],
      draft: sent,
      message: "Didn't catch which field to change. Tap the field to edit it.",
    });
    expect(next).toBe(d);
  });

  it("adds and removes tasks by difference, keeping the rest and their ids", () => {
    const d = base();
    const sent = toDraft(d);
    const [receipts, cross] = d.tasks;
    const kept = sent.tasks?.[1];
    if (!kept) throw new Error("sample draft has two tasks");
    const next = applyCorrection(d, sent, {
      understood: true,
      changed: ["tasks"],
      draft: {
        ...sent,
        tasks: [
          kept,
          {
            owner: { value: "client", status: "ok", evidence: "client to bring the sale deed" },
            description: "Bring the sale deed",
            evidence: "client to bring the sale deed",
          },
        ],
      },
    });
    expect(next.tasks.map((t) => t.description)).toEqual([
      "Prepare the cross-examination",
      "Bring the sale deed",
    ]);
    expect(next.tasks[0]?.id).toBe(cross?.id);
    expect(next.tasks.some((t) => t.id === receipts?.id)).toBe(false);
    expect(next.amended).toEqual([`task:${next.tasks[1]?.id}`]);
    expect(next.corrections.map((c) => [c.from, c.to])).toEqual([
      [{ owner: "client", description: "Bring the rent receipts" }, null],
      [null, { owner: "client", description: "Bring the sale deed" }],
    ]);
  });

  it("keeps a tap edit made while the correction was on its way", () => {
    const d = base();
    const sent = toDraft(d);
    const tapped = reviewReducer(d, {
      type: "addTask",
      description: "Call the clerk",
      owner: "lawyer",
    });
    const next = applyCorrection(tapped, sent, {
      understood: true,
      changed: ["outcome"],
      draft: { ...sent, outcome: { value: "heard", status: "ok", evidence: "it was heard" } },
    });
    expect(next.outcome.value).toBe("heard");
    expect(next.tasks.map((t) => t.description)).toContain("Call the clerk");
  });

  it("takes the highlighter off at the next tap edit", () => {
    const d = base();
    const sent = toDraft(d);
    const voiced = reviewReducer(d, {
      type: "voice",
      sent,
      result: {
        understood: true,
        changed: ["outcome"],
        draft: { ...sent, outcome: { value: "heard", status: "ok", evidence: "heard" } },
      },
    });
    expect(voiced.amended).toEqual(["outcome"]);
    expect(reviewReducer(voiced, { type: "purpose", value: "Orders" }).amended).toEqual([]);
  });
});

describe("extraction warnings", () => {
  it("knows which field each warning the server writes is about", () => {
    // Every warning in server/src/lawtion/extraction, as it reads today.
    const cases: [string, string | null][] = [
      ["Year not said for the next date: assumed 2027.", "next_date"],
      ["Next date 18 Jan 2027 guessed (no 'adjourned to'): check it.", "next_date"],
      ["Next date not found in the update: add it before saving.", "next_date"],
      ["Two possible next dates (14 Jan 2027, 15 Jan 2027): pick one.", "next_date"],
      ["Next date 17 Jan 2027 is a Sunday: check it.", "next_date"],
      ["Next date is more than a year away: check it.", "next_date"],
      ["AI suggested 15 Jan 2027 but it isn't in the transcript.", "next_date"],
      ["Rules and AI disagree on next date: pick one.", "next_date"],
      ["Rules and AI disagree on next purpose: pick one.", "next_purpose"],
      ["Rules and AI disagree on outcome: pick one.", "outcome"],
      ["Outcome not recognised: pick one.", "outcome"],
      ["Outcome read by the trained model: check it.", "outcome"],
      ["Rules and the trained model disagree on the outcome: pick one.", "outcome"],
      ["AI check unavailable right now: showing the rules result.", null],
    ];
    for (const [flag, field] of cases) expect(flagField(flag), flag).toBe(field);
  });

  it("drops a warning once the lawyer sets its field, and only that one", () => {
    const d = toReview({
      ...SAMPLE_DRAFT,
      flags: [
        "Year not said for the next date: assumed 2027.",
        "Outcome read by the trained model: check it.",
        "AI check unavailable right now: showing the rules result.",
      ],
    });
    expect(openFlags(d)).toHaveLength(3);
    const dated = reviewReducer(d, { type: "nextDate", value: "2026-12-07" });
    expect(openFlags(dated)).toEqual([
      "Outcome read by the trained model: check it.",
      "AI check unavailable right now: showing the rules result.",
    ]);
    const both = reviewReducer(dated, { type: "outcome", value: "heard" });
    expect(openFlags(both)).toEqual(["AI check unavailable right now: showing the rules result."]);
  });
});
