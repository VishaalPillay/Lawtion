import { create } from "zustand";

/**
 * The flight from the welcome into Today. The welcome stays on top while its mic flies at the
 * camera, and Today is already open underneath, so the moment the mic has passed, Today is
 * what was behind it.
 */
interface Flight {
  /** "flying": the mic is on its way. "open": the welcome's backdrop is clearing off Today. */
  phase: "none" | "flying" | "open";
  /** Today is drawn and measured, ready to be seen. */
  homeReady: boolean;
}

export const useFlight = create<Flight>(() => ({ phase: "none", homeReady: false }));
