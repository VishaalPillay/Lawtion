import { describe, expect, it } from "vitest";
import { AutoStop, DEFAULT_AUTO_STOP } from "./autoStop";
import { rmsToLevel } from "./mic";

const opts = { pauseMs: 2_500, noSpeechMs: 8_000, maxMs: 60_000 };

describe("auto-stop", () => {
  it("keeps listening while the lawyer talks, stops after a pause", () => {
    const a = new AutoStop(0, opts);
    a.level(0.5, 500);
    a.level(0.6, 2_000);
    expect(a.check(3_000)).toBeNull();
    a.level(0.05, 4_000); // quiet
    expect(a.check(4_400)).toBeNull();
    expect(a.check(4_500)).toBe("pause");
  });

  it("does not cut off before anything is said, but gives up eventually", () => {
    const a = new AutoStop(0, opts);
    a.level(0.05, 3_000);
    expect(a.check(7_999)).toBeNull();
    expect(a.check(8_000)).toBe("no-speech");
  });

  it("caps one update at a minute", () => {
    const a = new AutoStop(0, opts);
    a.heard(59_900);
    expect(a.check(60_000)).toBe("max");
  });

  it("maps quiet and loud audio onto the meter", () => {
    expect(rmsToLevel(0)).toBe(0);
    expect(rmsToLevel(0.01)).toBeCloseTo(0.2, 5);
    expect(rmsToLevel(1)).toBe(1);
  });
});

describe("auto-stop defaults", () => {
  it("lets a lawyer pause to think and speak softly without being cut off", () => {
    const a = new AutoStop(0);
    a.level(0.12, 1_000); // a soft voice at arm's length still counts as speech
    expect(a.check(4_500)).toBeNull(); // a 3.5 s pause to think
    expect(a.check(5_000)).toBe("pause");
    expect(DEFAULT_AUTO_STOP.maxMs).toBe(120_000);
  });
});
