/**
 * First-open flag for the welcome story. Per-device convenience only: it lives in
 * localStorage, and when storage is blocked (private mode) the welcome simply shows again.
 */
const KEY = "lawtion.onboarded.v1";

export function hasOnboarded(): boolean {
  try {
    return window.localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function markOnboarded(): void {
  try {
    window.localStorage.setItem(KEY, "1");
  } catch {
    // Storage blocked: nothing to remember, the app still works.
  }
}

export function resetOnboarding(): void {
  try {
    window.localStorage.removeItem(KEY);
  } catch {
    // ignore
  }
}
