import { create } from "zustand";
import type {
  Answer,
  CaseEditDraft,
  HearingDraft,
  NewCaseDraft,
  PaymentDraft,
  QuestionPlan,
  UnderstandChoice,
} from "@/lib/api/client";
import type { Edits } from "./intakeEdits";

/** What the AI check changed after the card was shown (the speech socket's `patch`). */
export interface Improved {
  draft: HearingDraft;
  /** The draft's field names, as the server sends them. */
  changed: string[];
}

/**
 * The one-mic flow as an explicit state machine:
 * idle -> listening -> processing -> one result step per intent:
 *   review (hearing update) <-> correcting -> saving -> share -> idle
 *   intake (new case) / payment / edit (change a case detail, D62): saved by their own tap
 *   answer (question): nothing to confirm
 *   choose (unclear): the lawyer picks, then one of the steps above
 * Only these transitions are legal; components render from `state.step`.
 */
export type CaptureState =
  | { step: "idle" }
  | { step: "listening"; partial: string }
  | { step: "processing"; transcript: string }
  | { step: "review"; draft: HearingDraft; improved?: Improved }
  | { step: "correcting"; draft: HearingDraft; partial: string }
  | { step: "saving"; draft: HearingDraft }
  | { step: "share"; hearingId: string }
  | { step: "intake"; draft: NewCaseDraft; edits?: Edits }
  | { step: "payment"; draft: PaymentDraft }
  | { step: "edit"; draft: CaseEditDraft }
  | { step: "answer"; transcript: string; answer: Answer; plan: QuestionPlan | null }
  | { step: "choose"; transcript: string; choices: UnderstandChoice[] }
  | { step: "error"; message: string; transcript?: string };

interface CaptureStore {
  state: CaptureState;
  set: (next: CaptureState) => void;
  reset: () => void;
}

export const useCaptureStore = create<CaptureStore>((set) => ({
  state: { step: "idle" },
  set: (next) => set({ state: next }),
  reset: () => set({ state: { step: "idle" } }),
}));
