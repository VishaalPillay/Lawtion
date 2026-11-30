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

// Lawyers stop to think mid-update ("...and the client has to, um, bring..."), and speak
// softly in a corridor with the phone at arm's length: 2.5 s and a 0.18 level ended real
// updates early in testing. The lawyer can always tap to stop sooner.
export const DEFAULT_AUTO_STOP: AutoStopOptions = {
  pauseMs: 4_000,
  noSpeechMs: 10_000,
  maxMs: 120_000,
};

/** Mic level (0-1) that counts as speech. */
export const SPEECH_LEVEL = 0.1;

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
  level(level: number, now: number, threshold = SPEECH_LEVEL) {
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
