import { AutoStop, type StopReason } from "./autoStop";
import { createAudioContext, type Mic, openMic } from "./mic";
import { openSttSocket } from "./sttSocket";
import { getRecognizer, transcriptOf } from "./webSpeech";

/**
 * One way to listen, whichever engine does the work:
 *   stream  — our AudioWorklet → WS /ws/stt → Sarvam (when the server has a key)
 *   browser — the phone's own Web Speech recognition (zero keys)
 *   none    — no voice here: the screen goes straight to typing
 * `startListening` must be called synchronously from the tap: iOS only starts audio and
 * recognition inside a user gesture.
 */

export type SpeechLang = "en" | "ta" | "mix";
export type Engine = "stream" | "browser" | "none";

export const SPEECH_LANGS: { value: SpeechLang; label: string }[] = [
  { value: "en", label: "EN" },
  { value: "ta", label: "தமிழ்" },
  { value: "mix", label: "Tanglish" },
];

export type SpeechErrorKind = "permission" | "network" | "no-speech" | "other";

export interface SpeechEvents {
  /** The whole transcript so far (not a delta). */
  onPartial: (text: string) => void;
  /** Loudness 0..1 for the glass mic. */
  onLevel: (level: number) => void;
  onEnd: (result: { transcript: string; reason: StopReason | "tap" }) => void;
  onError: (kind: SpeechErrorKind) => void;
}

export interface Listening {
  /** Stop and deliver what was heard. */
  stop: () => void;
  /** Stop and throw it away. */
  cancel: () => void;
}

export function pickEngine(
  streamConfigured: boolean,
  hasRecognizer = getRecognizer() !== null,
): Engine {
  if (streamConfigured) return "stream";
  return hasRecognizer ? "browser" : "none";
}

const STREAM_LANG: Record<SpeechLang, string> = { en: "en-IN", ta: "ta-IN", mix: "codemix" };
// The browser has no Tanglish model; Indian English copes best with mixed speech.
const BROWSER_LANG: Record<SpeechLang, string> = { en: "en-IN", ta: "ta-IN", mix: "en-IN" };

export function startListening(
  engine: Exclude<Engine, "none">,
  lang: SpeechLang,
  events: SpeechEvents,
): Listening {
  return engine === "stream" ? listenStream(lang, events) : listenBrowser(lang, events);
}

function listenStream(lang: SpeechLang, events: SpeechEvents): Listening {
  const ctx = createAudioContext(); // inside the tap, before any await
  const auto = new AutoStop(performance.now());
  let transcript = "";
  let mic: Mic | null = null;
  let over = false;
  let waitTimer = 0;

  const end = (reason: StopReason | "tap") => {
    if (over) return;
    over = true;
    clearInterval(ticker);
    clearTimeout(waitTimer);
    socket.close();
    events.onEnd({ transcript: transcript.trim(), reason });
  };
  const fail = (kind: SpeechErrorKind) => {
    if (over) return;
    over = true;
    clearInterval(ticker);
    mic?.stop();
    socket.close();
    events.onError(kind);
  };

  const socket = openSttSocket(STREAM_LANG[lang], {
    onPartial: (text) => {
      transcript = text;
      auto.heard(performance.now());
      events.onPartial(text);
    },
    onFinal: (text) => {
      transcript = text || transcript;
      end(pendingReason);
    },
    onError: () => (transcript ? end(pendingReason) : fail("network")),
  });

  let pendingReason: StopReason | "tap" = "tap";
  const stop = (reason: StopReason | "tap") => {
    if (over) return;
    pendingReason = reason;
    mic?.stop();
    mic = null;
    socket.finish();
    // If the final never comes, keep what was heard rather than lose it.
    waitTimer = window.setTimeout(() => end(reason), 4_000);
  };

  openMic(ctx, {
    onPcm: (frame) => socket.send(frame),
    onLevel: (level) => {
      auto.level(level, performance.now());
      events.onLevel(level);
    },
  }).then(
    (m) => {
      if (over) m.stop();
      else mic = m;
    },
    (e: unknown) =>
      fail(e instanceof DOMException && e.name === "NotAllowedError" ? "permission" : "other"),
  );

  const ticker = window.setInterval(() => {
    const reason = auto.check(performance.now());
    if (reason === "no-speech" && !transcript) fail("no-speech");
    else if (reason) stop(reason);
  }, 200);

  return {
    stop: () => stop("tap"),
    cancel: () => {
      over = true;
      clearInterval(ticker);
      clearTimeout(waitTimer);
      mic?.stop();
      socket.close();
    },
  };
}

function listenBrowser(lang: SpeechLang, events: SpeechEvents): Listening {
  const Recognizer = getRecognizer();
  if (!Recognizer) {
    queueMicrotask(() => events.onError("other"));
    return { stop: () => {}, cancel: () => {} };
  }
  const rec = new Recognizer();
  rec.lang = BROWSER_LANG[lang];
  rec.continuous = true;
  rec.interimResults = true;
  rec.maxAlternatives = 1;

  const auto = new AutoStop(performance.now());
  let transcript = "";
  let reason: StopReason | "tap" = "pause";
  let over = false;
  let level = 0;

  // Web Speech gives no audio level, so the glass pulses with each new piece of speech.
  const pulse = window.setInterval(() => {
    level *= 0.8;
    events.onLevel(level);
    const r = auto.check(performance.now());
    if (r && !over) {
      reason = r;
      rec.stop();
    }
  }, 100);

  const finish = () => {
    over = true;
    clearInterval(pulse);
  };

  rec.onresult = (e) => {
    transcript = transcriptOf(e.results);
    auto.heard(performance.now());
    level = 0.55 + Math.random() * 0.45;
    events.onPartial(transcript);
  };
  rec.onerror = (e) => {
    if (over || e.error === "aborted") return;
    if (e.error === "no-speech" && transcript) return; // a pause after speech: onend delivers it
    finish();
    events.onError(
      e.error === "not-allowed" || e.error === "service-not-allowed"
        ? "permission"
        : e.error === "no-speech"
          ? "no-speech"
          : e.error === "network"
            ? "network"
            : "other",
    );
  };
  rec.onend = () => {
    if (over) return;
    finish();
    if (transcript) events.onEnd({ transcript, reason });
    else events.onError("no-speech");
  };

  try {
    rec.start();
  } catch {
    finish();
    queueMicrotask(() => events.onError("other"));
  }

  return {
    stop: () => {
      reason = "tap";
      rec.stop();
    },
    cancel: () => {
      finish();
      rec.abort();
    },
  };
}
