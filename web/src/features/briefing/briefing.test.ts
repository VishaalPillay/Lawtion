import { format } from "date-fns";
import { afterEach, describe, expect, it, vi } from "vitest";
import { briefingScript, nextCourtDay, readAloudVoiced, speakable } from "./briefing";
import { SAMPLE_BRIEFING } from "./sample";

const day = (d: Date) => format(d, "EEEE, d MMMM yyyy");

describe("briefing", () => {
  it("briefs the next day court sits: tomorrow, or Monday after a Friday or the weekend", () => {
    expect(day(nextCourtDay(new Date(2026, 10, 30, 19)))).toBe("Tuesday, 1 December 2026");
    expect(day(nextCourtDay(new Date(2026, 11, 4, 19)))).toBe("Monday, 7 December 2026");
    expect(day(nextCourtDay(new Date(2026, 10, 29, 9)))).toBe("Monday, 30 November 2026");
  });

  it("says case titles and numbers the way a person does", () => {
    expect(speakable("Ramesh vs Suresh, O.S. No. 412 of 2025")).toBe(
      "Ramesh versus Suresh, O.S. number 412 of 2025",
    );
  });

  it("reads the date in full, then each hall and its hearings, from the diary only", () => {
    expect(briefingScript(SAMPLE_BRIEFING).map((l) => l.text)).toEqual([
      "Monday, 30 November 2026. 3 hearings, in 2 halls.",
      "In Hall 4, II Additional District Court, Chennai.",
      "Ramesh versus Suresh, O.S. number 412 of 2025, for evidence. Client: Ramesh Kumar. 2 open tasks.",
      "Ramesh versus Saravanan, O.S. number 88 of 2024.",
      "In Court 7, Metropolitan Magistrate Court, Saidapet.",
      "Anita Sharma versus Bright Builders, C.C. number 2031 of 2025, for cross-examination. Client: Anita Sharma. One open task.",
      "That's the board.",
    ]);
  });

  it("says plainly when nothing is listed", () => {
    expect(briefingScript({ for_date: "2026-12-05", total: 0, halls: [] })).toEqual([
      { key: "intro", text: "Saturday, 5 December 2026. Nothing is listed." },
    ]);
  });
});

describe("readAloudVoiced", () => {
  // A stand-in <audio>: "plays" a clip by ending it on the next tick.
  class FakeAudio {
    src = "";
    onended: (() => void) | null = null;
    onerror: (() => void) | null = null;
    played: string[] = [];
    play() {
      this.played.push(this.src);
      if (!this.src.startsWith("data:")) setTimeout(() => this.onended?.(), 0);
      return Promise.resolve();
    }
    pause() {}
  }
  const lines = [
    { key: "intro", text: "Monday. 2 hearings." },
    { key: "a", text: "Ramesh vs Suresh." },
    { key: "outro", text: "That's the board." },
  ];

  afterEach(() => vi.unstubAllGlobals());

  it("plays each line with the server voice, in order, then ends", async () => {
    vi.stubGlobal("Audio", FakeAudio);
    vi.stubGlobal("URL", { createObjectURL: (b: Blob) => `blob:${b.size}`, revokeObjectURL() {} });
    const heard: string[] = [];
    const speak = vi.fn(async (text: string) => new Blob([text]));
    await new Promise<void>((done) => {
      readAloudVoiced(lines, { onLine: (k) => heard.push(k), onEnd: done }, speak);
    });
    expect(heard).toEqual(["intro", "a", "outro"]);
    expect(speak.mock.calls.map((c) => c[0])).toEqual(lines.map((l) => l.text));
  });

  it("hands the rest to the phone's voice when the server voice fails", async () => {
    vi.stubGlobal("Audio", FakeAudio);
    vi.stubGlobal("URL", { createObjectURL: () => "blob:x", revokeObjectURL() {} });
    const said: string[] = [];
    vi.stubGlobal("speechSynthesis", {
      cancel() {},
      getVoices: () => [],
      speak: (u: { text: string }) => said.push(u.text),
    });
    vi.stubGlobal(
      "SpeechSynthesisUtterance",
      class {
        constructor(public text: string) {}
      },
    );
    const speak = vi.fn(async (text: string) => {
      if (text.startsWith("Ramesh")) throw new Error("voice down");
      return new Blob([text]);
    });
    readAloudVoiced(lines, { onLine: () => {}, onEnd: () => {} }, speak);
    await vi.waitFor(() => expect(said).toEqual(["Ramesh vs Suresh.", "That's the board."]));
  });
});
