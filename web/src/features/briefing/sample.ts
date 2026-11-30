import type { Briefing } from "./briefing";

/** A fictional briefing for tests: two halls, three hearings. Never real client data. */
export const SAMPLE_BRIEFING: Briefing = {
  for_date: "2026-11-30",
  total: 3,
  halls: [
    {
      court_hall: "Hall 4",
      court_name: "II Additional District Court, Chennai",
      hearings: [
        {
          case_id: "00000000-0000-4000-8000-000000000412",
          case_number: "O.S. No. 412 of 2025",
          title: "Ramesh vs Suresh",
          purpose: "Evidence",
          client_name: "Ramesh Kumar",
          open_task_count: 2,
        },
        {
          case_id: "00000000-0000-4000-8000-000000000088",
          case_number: "O.S. No. 88 of 2024",
          title: "Ramesh vs Saravanan",
          purpose: null,
          client_name: null,
          open_task_count: 0,
        },
      ],
    },
    {
      court_hall: "Court 7",
      court_name: "Metropolitan Magistrate Court, Saidapet",
      hearings: [
        {
          case_id: "00000000-0000-4000-8000-000000002031",
          case_number: "C.C. No. 2031 of 2025",
          title: "Anita Sharma vs Bright Builders",
          purpose: "Cross-examination",
          client_name: "Anita Sharma",
          open_task_count: 1,
        },
      ],
    },
  ],
};
