import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { SttHandlers } from "./sttSocket";
import type { Recognizer } from "./webSpeech";

// The test plays the relay and the phone's recognizer.
let relay: SttHandlers | null = null;
const socket = { send: vi.fn(), finish: vi.fn(), close: vi.fn() };
const micStop = vi.fn();
let recognizers: FakeRecognizer[] = [];
let hasRecognizer = true;

class FakeRecognizer implements Recognizer {
  lang = "";
  continuous = false;
  interimResults = false;
  maxAlternatives = 1;
  onresult: Recognizer["onresult"] = null;
  onerror: Recognizer["onerror"] = null;
  onend: Recognizer["onend"] = null;
  start = vi.fn();
  stop = vi.fn(() => this.onend?.());
  abort = vi.fn();
  constructor() {
    recognizers.push(this);
  }
  hear(text: string) {
    const result = Object.assign([{ transcript: text, confidence: 0.9 }], { isFinal: true });
    const results = Object.assign([result], { item: () => result });
    this.onresult?.({ results } as unknown as SpeechRecognitionEvent);
  }
}

vi.mock("./sttSocket", () => ({
  openSttSocket: (_lang: string, handlers: SttHandlers) => {
    relay = handlers;
    return socket;
  },
}));
vi.mock("./mic", () => ({
  createAudioContext: () => ({}),
  openMic: () => Promise.resolve({ stop: micStop }),
}));
vi.mock("./webSpeech", async (original) => ({
  ...(await original<typeof import("./webSpeech")>()),
  getRecognizer: () => (hasRecognizer ? FakeRecognizer : null),
}));

const { resetStreamHealth, startListening } = await import("./speech");

function listen() {
  const events = {
    onPartial: vi.fn(),
    onLevel: vi.fn(),
    onEnd: vi.fn(),
    onError: vi.fn(),
    onPhoneRecognizer: vi.fn(),
    onStopping: vi.fn(),
  };
  const session = startListening("stream", "en", events);
  return { events, session };
}

describe("stream fallback", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    relay = null;
    recognizers = [];
    hasRecognizer = true;
    resetStreamHealth();
    vi.clearAllMocks();
  });
  afterEach(() => vi.useRealTimers());

  it("hands over to the phone's recognizer when the stream fails before any words", async () => {
    const { events, session } = listen();
    await vi.advanceTimersByTimeAsync(0); // the mic opens
    relay?.onError("Lost the connection to speech recognition");

    expect(events.onError).not.toHaveBeenCalled();
    expect(socket.close).toHaveBeenCalled();
    expect(micStop).toHaveBeenCalled();
    expect(recognizers).toHaveLength(1);
    expect(recognizers[0]?.start).toHaveBeenCalled();

    recognizers[0]?.hear("Ramesh versus Suresh adjourned");
    session.stop();
    expect(events.onEnd).toHaveBeenCalledWith({
      transcript: "Ramesh versus Suresh adjourned",
      reason: "tap",
    });
  });

  it("says the phone's recognizer took over, and tries the stream again next tap", () => {
    const { events } = listen();
    expect(events.onPhoneRecognizer).not.toHaveBeenCalled();
    relay?.onError("closed early");
    expect(events.onPhoneRecognizer).toHaveBeenCalledWith(true);

    relay = null;
    const next = listen();
    expect(relay).not.toBeNull();
    expect(next.events.onPhoneRecognizer).not.toHaveBeenCalled();
  });

  it("starts the recognizer inside the next tap when it wouldn't start by itself", () => {
    listen();
    relay?.onError("closed early");
    recognizers[0]?.onerror?.({ error: "not-allowed" } as SpeechRecognitionErrorEvent);

    relay = null;
    const second = listen();
    expect(relay).toBeNull();
    expect(recognizers).toHaveLength(2);
    expect(second.events.onPhoneRecognizer).toHaveBeenCalledWith(false);

    listen();
    expect(relay).not.toBeNull();
  });

  it("calls an unanswered stop a lost connection, not an empty update", async () => {
    const { events, session } = listen();
    session.stop();
    expect(events.onStopping).toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(9_000); // a slow connection still has time
    expect(events.onError).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1_000);
    expect(events.onError).toHaveBeenCalledWith("network");
    expect(events.onEnd).not.toHaveBeenCalled();
  });

  it("keeps what the stream heard when it drops mid-sentence", () => {
    const { events } = listen();
    relay?.onPartial("Ramesh versus Suresh");
    relay?.onError("Lost the connection to speech recognition");
    expect(events.onEnd).toHaveBeenCalledWith({
      transcript: "Ramesh versus Suresh",
      reason: "tap",
    });
    expect(recognizers).toHaveLength(0);
  });

  it("does not start listening again after the lawyer stopped", () => {
    const { events, session } = listen();
    session.stop();
    relay?.onError("closed early");
    expect(recognizers).toHaveLength(0);
    expect(events.onError).toHaveBeenCalledWith("network");
  });

  it("reports the network error when the phone has no recognizer either", () => {
    hasRecognizer = false;
    const { events } = listen();
    relay?.onError("closed early");
    expect(events.onError).toHaveBeenCalledWith("network");
  });

  it("cancel stops the recognizer it handed over to", () => {
    const { session } = listen();
    relay?.onError("closed early");
    session.cancel();
    expect(recognizers[0]?.abort).toHaveBeenCalled();
  });
});
