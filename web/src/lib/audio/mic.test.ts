import { afterEach, describe, expect, it, vi } from "vitest";
import { createAudioContext, warmAudio } from "./mic";

describe("warmAudio", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  const stub = () => {
    const made: { close: ReturnType<typeof vi.fn> }[] = [];
    vi.stubGlobal(
      "AudioContext",
      class {
        close = vi.fn(async () => undefined);
        constructor() {
          made.push(this);
        }
      },
    );
    return made;
  };

  it("hands the context made in the tap to the next recording, once", () => {
    vi.useFakeTimers();
    const made = stub();
    warmAudio();
    expect(createAudioContext()).toBe(made[0]);
    expect(createAudioContext()).toBe(made[1]);
    vi.advanceTimersByTime(10_000);
    expect(made[0]?.close).not.toHaveBeenCalled(); // in use: the recording closes it
  });

  it("closes it when nothing records", () => {
    vi.useFakeTimers();
    const made = stub();
    warmAudio();
    vi.advanceTimersByTime(10_000);
    expect(made[0]?.close).toHaveBeenCalledOnce();
  });
});
