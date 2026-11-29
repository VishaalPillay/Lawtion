/**
 * Client side of the streaming STT relay, `WS /ws/stt` (server: workstream B relays to Sarvam
 * realtime). Proposed protocol, written down in lib/audio/README.md for B to match:
 *
 *   connect  /ws/stt?lang=en-IN|ta-IN|codemix&sample_rate=16000
 *   client → binary frames: Int16 little-endian mono PCM, 100 ms each
 *   client → text {"type":"stop"} when the lawyer stops
 *   server → text {"type":"partial","text":"…"} (full text so far) and one {"type":"final","text":"…"}
 *   server → text {"type":"error","message":"…"}; the server closes after the final
 */

export interface SttHandlers {
  onPartial: (text: string) => void;
  onFinal: (text: string) => void;
  onError: (message: string) => void;
}

export interface SttSocket {
  send: (frame: Int16Array) => void;
  /** Ask for the final transcript. */
  finish: () => void;
  close: () => void;
}

type ServerMessage =
  | { type: "partial"; text: string }
  | { type: "final"; text: string }
  | { type: "error"; message: string };

export function sttUrl(lang: string, origin: Location = window.location): string {
  const scheme = origin.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${origin.host}/ws/stt?lang=${encodeURIComponent(lang)}&sample_rate=16000`;
}

export function openSttSocket(lang: string, handlers: SttHandlers): SttSocket {
  const ws = new WebSocket(sttUrl(lang));
  ws.binaryType = "arraybuffer";
  const queued: ArrayBuffer[] = [];
  let finished = false;
  let gotFinal = false;
  let stopQueued = false;

  ws.onopen = () => {
    for (const buf of queued) ws.send(buf);
    queued.length = 0;
    if (stopQueued) ws.send(JSON.stringify({ type: "stop" }));
  };
  ws.onmessage = (e: MessageEvent) => {
    if (typeof e.data !== "string") return;
    let msg: ServerMessage;
    try {
      msg = JSON.parse(e.data) as ServerMessage;
    } catch {
      return;
    }
    if (msg.type === "partial") handlers.onPartial(msg.text);
    else if (msg.type === "final") {
      gotFinal = true;
      handlers.onFinal(msg.text);
    } else if (msg.type === "error") handlers.onError(msg.message);
  };
  ws.onerror = () => {
    if (!gotFinal) handlers.onError("Lost the connection to speech recognition");
  };
  ws.onclose = () => {
    if (!gotFinal && !finished) handlers.onError("Speech recognition closed early");
  };

  return {
    send: (frame) => {
      const buf = frame.buffer as ArrayBuffer;
      if (ws.readyState === WebSocket.OPEN) ws.send(buf);
      else if (ws.readyState === WebSocket.CONNECTING) queued.push(buf);
    },
    finish: () => {
      if (finished) return; // one stop per session, however often auto-stop asks
      finished = true;
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "stop" }));
      else stopQueued = true;
    },
    close: () => {
      finished = true;
      ws.onclose = null;
      ws.onerror = null;
      ws.close();
    },
  };
}
