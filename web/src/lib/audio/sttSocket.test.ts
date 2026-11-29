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
});
