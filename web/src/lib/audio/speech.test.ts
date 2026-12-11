import { afterEach, describe, expect, it, vi } from "vitest";
import type { UnderstandResult } from "@/lib/api/client";
import { awaitUnderstanding, pickEngine } from "./speech";
import { sttUrl } from "./sttSocket";
import { transcriptOf } from "./webSpeech";

function results(parts: [string, boolean][]): SpeechRecognitionResultList {
  const list = parts.map(([transcript, isFinal]) =>
    Object.assign([{ transcript, confidence: 0.9 }], { isFinal }),
  );
  return Object.assign(list, {
    item: (i: number) => list[i],
  }) as unknown as SpeechRecognitionResultList;
}

describe("voice engines", () => {
  it("streams to our server when it has a key, else uses the phone, else typing", () => {
    expect(pickEngine(true, false)).toBe("stream");
    expect(pickEngine(false, true)).toBe("browser");
    expect(pickEngine(false, false)).toBe("none");
  });

  it("joins final and still-forming speech into one transcript", () => {
    expect(
      transcriptOf(
        results([
          ["Ramesh versus Suresh", true],
          [" adjourned to eighteenth", false],
        ]),
      ),
    ).toBe("Ramesh versus Suresh adjourned to eighteenth");
  });

  it("points the stream at the same origin, secure when the page is", () => {
    const https = { protocol: "https:", host: "lawtion.example" } as Location;
    expect(sttUrl("ta-IN", https)).toBe(
      "wss://lawtion.example/ws/stt?lang=ta-IN&sample_rate=16000",
    );
    const http = { protocol: "http:", host: "localhost:5173" } as Location;
    expect(sttUrl("codemix", http)).toBe(
      "ws://localhost:5173/ws/stt?lang=codemix&sample_rate=16000",
    );
  });
});

describe("the reading on the speech socket", () => {
  afterEach(() => vi.useRealTimers());

  const reading = (ai_pending: boolean) =>
    ({ intent: "payment", confidence: 0.9, source: "rules", ai_pending }) as UnderstandResult;

  it("settles on an understood that needs no AI check, and lets the socket go", async () => {
    const close = vi.fn();
    const w = awaitUnderstanding(close);
    w.understood(reading(false));
    expect(await w.understanding.first).toEqual(reading(false));
    expect(await w.understanding.last).toEqual({ result: reading(false), changed: [] });
    expect(close).toHaveBeenCalledOnce();
  });

  it("waits for the AI check's patch when one is running", async () => {
    const close = vi.fn();
    const w = awaitUnderstanding(close);
    w.understood(reading(true));
    expect(await w.understanding.first).toEqual(reading(true));
    expect(close).not.toHaveBeenCalled();
    const checked = { ...reading(false), source: "llm" } as UnderstandResult;
    w.patched(checked, ["amount_paise"]);
    expect(await w.understanding.last).toEqual({ result: checked, changed: ["amount_paise"] });
    expect(close).toHaveBeenCalledOnce();
  });

  it("keeps the rules reading when the check never comes", async () => {
    vi.useFakeTimers();
    const w = awaitUnderstanding(vi.fn());
    w.understood(reading(true));
    vi.advanceTimersByTime(5_000);
    expect(await w.understanding.last).toEqual({ result: reading(true), changed: [] });
  });

  it("gives null when nothing was understood, so the page asks over HTTP", async () => {
    vi.useFakeTimers();
    const timedOut = awaitUnderstanding(vi.fn());
    vi.advanceTimersByTime(3_000);
    expect(await timedOut.understanding.first).toBeNull();
    const closed = awaitUnderstanding(vi.fn());
    closed.done();
    expect(await closed.understanding.first).toBeNull();
    expect(await closed.understanding.last).toBeNull();
  });
});
