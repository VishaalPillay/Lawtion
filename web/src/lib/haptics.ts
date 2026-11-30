/**
 * A short tick when recording starts and stops, so the lawyer feels it in a noisy corridor
 * without looking. Android only: iOS Safari has no vibration API, and it does nothing there.
 */
export function tick() {
  try {
    navigator.vibrate?.(12);
  } catch {
    // Some browsers throw outside a user gesture; a missed tick is fine.
  }
}
