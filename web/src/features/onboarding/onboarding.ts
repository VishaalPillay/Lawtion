/**
 * Whether the welcome screen has been seen, so `/` can open on it.
 *
 * In a browser tab, opening the site (lawtion.vercel.app) shows the welcome on every new
 * visit: the flag lives in sessionStorage, so it lasts while the tab is open and moving
 * around the app goes straight to the diary. Installed on the home screen, the app opens
 * like an app: the flag lives in localStorage and the welcome shows only the first time.
 * When storage is blocked (private mode) the welcome simply shows again.
 */
const KEY = "lawtion.onboarded.v1";

/** Launched from the home screen (Android/desktop PWA, or iOS's own flag). */
export function isInstalledApp(): boolean {
  try {
    const iosStandalone = (navigator as Navigator & { standalone?: boolean }).standalone === true;
    return iosStandalone || window.matchMedia("(display-mode: standalone)").matches;
  } catch {
    return false;
  }
}

function store(): Storage {
  return isInstalledApp() ? window.localStorage : window.sessionStorage;
}

export function hasOnboarded(): boolean {
  try {
    return store().getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function markOnboarded(): void {
  try {
    store().setItem(KEY, "1");
  } catch {
    // Storage blocked: nothing to remember, the app still works.
  }
}

export function resetOnboarding(): void {
  try {
    window.localStorage.removeItem(KEY);
    window.sessionStorage.removeItem(KEY);
  } catch {
    // ignore
  }
}
