import { create } from "zustand";

interface Stage {
  /**
   * Whether the home glass mic is on screen. While it is, the glass is the record button, so
   * the tab bar's mic stands by; once the docket slides over it, the ember mic wakes up.
   */
  micInView: boolean;
  setMicInView: (v: boolean) => void;
}

export const useStage = create<Stage>((set) => ({
  micInView: false,
  setMicInView: (micInView) => set((s) => (s.micInView === micInView ? s : { micInView })),
}));
