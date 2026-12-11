import { afterEach, describe, expect, it, vi } from "vitest";
import { openSttSocket } from "./sttSocket";

class FakeSocket {
  static OPEN = 1;
  static CONNECTING = 0;
  static last: FakeSocket;
  readyState = FakeSocket.OPEN;
  binaryType = "";
  sent: unknown[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((e: MessageEvent) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: (() => void) | null = null;
  constructor(public url: string) {
    FakeSocket.last = this;
  }
  send(data: unknown) {
    this.sent.push(data);
  }
  close() {}
}

const handlers = { onPartial: vi.fn(), onFinal: vi.fn(), onError: vi.fn() };

const say = (msg: unknown) =>
  FakeSocket.last.onmessage?.({ data: JSON.stringify(msg) } as MessageEvent);

describe("openSttSocket", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("sends one stop however often finish is called", () => {
    vi.stubGlobal("WebSocket", FakeSocket);
    const socket = openSttSocket("en-IN", handlers);
    socket.finish();
    socket.finish();
    socket.finish();
    const stops = FakeSocket.last.sent.filter((d) => d === JSON.stringify({ type: "stop" }));
    expect(stops).toHaveLength(1);
  });

  it("queues the stop until the socket opens", () => {
    vi.stubGlobal("WebSocket", FakeSocket);
    const socket = openSttSocket("en-IN", handlers);
    FakeSocket.last.readyState = FakeSocket.CONNECTING;
    socket.finish();
    expect(FakeSocket.last.sent).toHaveLength(0);
    FakeSocket.last.readyState = FakeSocket.OPEN;
    FakeSocket.last.onopen?.();
    expect(FakeSocket.last.sent).toEqual([JSON.stringify({ type: "stop" })]);
  });

  it("passes on what the words meant, then the AI check's changed fields", () => {
    vi.stubGlobal("WebSocket", FakeSocket);
    const onUnderstood = vi.fn();
    const onPatch = vi.fn();
    openSttSocket("en", { ...handlers, onUnderstood, onPatch });
    const result = { intent: "payment", confidence: 0.9, ai_pending: true };
    say({ type: "final", text: "Murugan paid 2000" });
    say({ type: "understood", result });
    say({ type: "patch", changed: { amount_paise: 200000, flags: [] }, result });
    expect(onUnderstood).toHaveBeenCalledWith(result);
    expect(onPatch).toHaveBeenCalledWith(result, ["amount_paise", "flags"]);
  });

  it("treats the server closing after the final as done, not an error", () => {
    vi.stubGlobal("WebSocket", FakeSocket);
    const onError = vi.fn();
    const onDone = vi.fn();
    openSttSocket("en", { ...handlers, onError, onDone });
    say({ type: "final", text: "What do I have tomorrow" });
    FakeSocket.last.onclose?.();
    expect(onDone).toHaveBeenCalledOnce();
    expect(onError).not.toHaveBeenCalled();
  });
});
