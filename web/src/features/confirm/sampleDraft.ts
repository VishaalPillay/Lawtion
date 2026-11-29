import { DEMO_IDS } from "@/features/diary/diary";
import type { HearingDraft } from "@/lib/api/client";

/**
 * A realistic, fully fictional draft (case from fixtures/seed/demo.yaml) for tests and for
 * previewing the confirm card while the rule extractor is still a stub. Never real client data.
 */
export const SAMPLE_DRAFT: HearingDraft = {
  transcript:
    "Ramesh versus Suresh, adjourned to eighteenth January for evidence. Court directed the respondent to file the rent ledger. Client has to bring the rent receipts. I need to prepare the cross-examination.",
  input_language: "en",
  hearing_date: "2026-11-30",
  case_match: {
    status: "matched",
    case_id: DEMO_IDS.ramesh412,
    candidates: [
      {
        case_id: DEMO_IDS.ramesh412,
        case_number: "O.S. No. 412 of 2025",
        title: "Ramesh vs Suresh",
        score: 0.94,
      },
      {
        case_id: DEMO_IDS.ramesh88,
        case_number: "O.S. No. 88 of 2024",
        title: "Ramesh vs Saravanan",
        score: 0.41,
      },
    ],
  },
  outcome: { value: "adjourned", status: "ok", evidence: "adjourned" },
  next_date: {
    value: "2027-01-18",
    status: "inferred",
    evidence: "eighteenth January",
    note: "Year not said; assumed 2027, the next January.",
  },
  next_purpose: { value: "Evidence", status: "ok", evidence: "for evidence" },
  directions: [
    {
      value: "Respondent to file the rent ledger",
      status: "ok",
      evidence: "Court directed the respondent to file the rent ledger",
    },
  ],
  tasks: [
    {
      owner: { value: "client", status: "ok", evidence: "Client has to bring" },
      description: "Bring the rent receipts",
      evidence: "Client has to bring the rent receipts",
    },
    {
      owner: { value: "lawyer", status: "ok", evidence: "I need to" },
      description: "Prepare the cross-examination",
      evidence: "I need to prepare the cross-examination",
    },
  ],
  extraction_source: "rules",
  flags: [],
};
