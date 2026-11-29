/**
 * Decides when to stop listening by itself: after the lawyer has spoken and then paused, or
 * after a hard time limit. Fed with timestamps so it is pure and testable.
 */
export interface AutoStopOptions {
  /** Silence after speech that ends the recording. */
  pauseMs: number;
  /** Nothing said at all: give up after this long. */
  noSpeechMs: number;
  /** Hard cap on one update. */
  maxMs: number;
}

export const DEFAULT_AUTO_STOP: AutoStopOptions = {
  pauseMs: 2_500,
  noSpeechMs: 8_000,
  maxMs: 60_000,
};

export type StopReason = "pause" | "no-speech" | "max";

export class AutoStop {
  private readonly startedAt: number;
  private lastSpeechAt: number | null = null;

  constructor(
    now: number,
    private readonly options: AutoStopOptions = DEFAULT_AUTO_STOP,
  ) {
    this.startedAt = now;
  }

  /** Record that speech was heard (a loud frame, or a new recognition result). */
  heard(now: number) {
    this.lastSpeechAt = now;
  }

  /** Feed a level reading; anything above `threshold` counts as speech. */
  level(level: number, now: number, threshold = 0.18) {
    if (level >= threshold) this.heard(now);
  }

  /** Whether to stop now, and why. */
  check(now: number): StopReason | null {
    if (now - this.startedAt >= this.options.maxMs) return "max";
    if (this.lastSpeechAt === null) {
      return now - this.startedAt >= this.options.noSpeechMs ? "no-speech" : null;
    }
    return now - this.lastSpeechAt >= this.options.pauseMs ? "pause" : null;
  }
}
