import { describe, expect, it } from "vitest";
import { pickEngine } from "./speech";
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
