import { useEffect, useState } from "react";

/** Chrome's install event; not in TypeScript's DOM lib. */
interface InstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

let deferred: InstallPromptEvent | null = null;
const listeners = new Set<() => void>();
const changed = () => {
  for (const l of listeners) l();
};

/**
 * Catch Android Chrome's install offer as early as possible (it fires once, at load), so a
 * LAWTION button can offer it later instead of the browser's own mini-bar.
 */
export function listenForInstall() {
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferred = e as InstallPromptEvent;
    changed();
  });
  window.addEventListener("appinstalled", () => {
    deferred = null;
    changed();
  });
}

export function isStandalone(): boolean {
  return (
    window.matchMedia?.("(display-mode: standalone)").matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

/** iPhone or iPad, including iPads that report themselves as a Mac. */
export function isIos(ua = navigator.userAgent, touch = navigator.maxTouchPoints): boolean {
  return /iPad|iPhone|iPod/.test(ua) || (/Macintosh/.test(ua) && touch > 1);
}

export type InstallState = "installed" | "prompt" | "ios" | "unavailable";

/**
 * How this phone can install LAWTION: already installed, Chrome's own prompt (Android), the
 * Share → Add to Home Screen steps (iOS Safari has no prompt), or not at all.
 */
export function useInstall(): { state: InstallState; install: () => Promise<void> } {
  const [, rerender] = useState(0);
  useEffect(() => {
    const l = () => rerender((n) => n + 1);
    listeners.add(l);
    return () => {
      listeners.delete(l);
    };
  }, []);
  const state: InstallState = isStandalone()
    ? "installed"
    : deferred
      ? "prompt"
      : isIos()
        ? "ios"
        : "unavailable";
  const install = async () => {
    if (!deferred) return;
    const e = deferred;
    await e.prompt();
    await e.userChoice;
    deferred = null;
    changed();
  };
  return { state, install };
}
