import { create } from "zustand";
import type { HearingDraft } from "@/lib/api/client";

/**
 * The after-hearing flow as an explicit state machine:
 * idle -> listening -> processing -> review <-> correcting -> saving -> share -> idle
 * Only these transitions are legal; components render from `state.step`.
 */
export type CaptureState =
  | { step: "idle" }
  | { step: "listening"; partial: string }
  | { step: "processing"; transcript: string }
  | { step: "review"; draft: HearingDraft }
  | { step: "correcting"; draft: HearingDraft; partial: string }
  | { step: "saving"; draft: HearingDraft }
  | { step: "share"; hearingId: string }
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
