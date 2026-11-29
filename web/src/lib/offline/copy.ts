/**
 * The last diary that loaded, kept on this phone so it can still be read with no signal.
 * Device-only: it never leaves the phone, and "Delete my data" clears it with the outbox.
 */
const DIARY_KEY = "lawtion.diary.v1";

export function keepDiaryCopy(diary: unknown) {
  try {
    localStorage.setItem(DIARY_KEY, JSON.stringify({ savedAt: new Date().toISOString(), diary }));
  } catch {
    // Storage full or blocked: the live diary still works.
  }
}

export function diaryCopy<T>(): { savedAt: string; diary: T } | null {
  try {
    const raw = localStorage.getItem(DIARY_KEY);
    return raw ? (JSON.parse(raw) as { savedAt: string; diary: T }) : null;
  } catch {
    return null;
  }
}

/** Forget everything kept on this phone: the diary copy and any waiting updates. */
export async function forgetLocalData() {
  try {
    localStorage.removeItem(DIARY_KEY);
  } catch {
    // nothing kept
  }
  if (typeof indexedDB !== "undefined") {
    const { clearQueued } = await import("./outbox");
    await clearQueued();
  }
}
