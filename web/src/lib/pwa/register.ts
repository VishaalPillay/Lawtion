import { create } from "zustand";

/**
 * A new version of the app is waiting. The service worker never swaps itself in mid-use:
 * the lawyer taps Update when they are ready (never in the middle of a recording).
 */
interface UpdateState {
  ready: boolean;
  apply: (() => void) | null;
  dismiss: () => void;
}

export const useAppUpdate = create<UpdateState>((set) => ({
  ready: false,
  apply: null,
  dismiss: () => set({ ready: false }),
}));

/** Register the service worker in production builds only. */
export async function registerServiceWorker() {
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;
  const { registerSW } = await import("virtual:pwa-register");
  const update = registerSW({
    immediate: true,
    onNeedRefresh: () => useAppUpdate.setState({ ready: true, apply: () => void update(true) }),
  });
}
