import type { InputLanguage, UnderstandResult } from "@/lib/api/client";
import { AutoStop, type StopReason } from "./autoStop";
import { createAudioContext, type Mic, openMic } from "./mic";
import { openSttSocket } from "./sttSocket";
import { getRecognizer, transcriptOf } from "./webSpeech";

/**
 * One way to listen, whichever engine does the work:
 *   stream  — our AudioWorklet → WS /ws/stt → Sarvam (when the server has a key). If it
 *             fails before any words come back, it hands over to `browser` mid-recording
 *             and says so; the next tap tries the stream again.
 *   browser — the phone's own Web Speech recognition (zero keys)
 *   none    — no voice here: the screen goes straight to typing
 * `startListening` must be called synchronously from the tap: iOS only starts audio and
 * recognition inside a user gesture.
 */

/** The language the lawyer is speaking: the server's five input languages. */
export type SpeechLang = InputLanguage;
export type Engine = "stream" | "browser" | "none";

/** In the order the mic offers them. `name` is the language in English, for scripts. */
export const SPEECH_LANGS: { value: SpeechLang; label: string; name?: string }[] = [
  { value: "en", label: "English" },
  { value: "ta", label: "தமிழ்", name: "Tamil" },
  { value: "ta_en", label: "Tanglish" },
  { value: "hi", label: "हिंदी", name: "Hindi" },
  { value: "hi_en", label: "Hinglish" },
];

export const speechLangLabel = (lang: SpeechLang) =>
  SPEECH_LANGS.find((l) => l.value === lang)?.label ?? lang;

const LANG_KEY = "lawtion.speechLang.v1";

/** The language the lawyer last spoke in, remembered per device. Tanglish by default. */
export function savedSpeechLang(): SpeechLang {
  try {
    const v = window.localStorage.getItem(LANG_KEY);
    if (v === "mix") return "ta_en"; // saved before Hindi came in
    return SPEECH_LANGS.find((l) => l.value === v)?.value ?? "ta_en";
  } catch {
    return "ta_en";
  }
}

export function saveSpeechLang(lang: SpeechLang) {
  try {
    window.localStorage.setItem(LANG_KEY, lang);
  } catch {
    // per-device convenience only
  }
}

export type SpeechErrorKind = "permission" | "network" | "no-speech" | "other";

/** The AI check's reading, and the names of the fields it changed (none: nothing changed). */
export interface Checked {
  result: UnderstandResult;
  changed: string[];
}

/**
 * What the server made of the words, sent on the speech socket itself (stream engine only,
 * §7.2): no second request after the lawyer stops.
 */
export interface Understanding {
  /** From rules, right after the words. Null if it didn't come: ask over HTTP instead. */
  first: Promise<UnderstandResult | null>;
  /** After the AI check, if one ran; else the first result again. Null with no first. */
  last: Promise<Checked | null>;
  /** Stop waiting and let the socket go. */
  close: () => void;
}

export interface Heard {
  transcript: string;
  reason: StopReason | "tap";
  /** Present when the server is reading the words on the same socket. */
  understanding?: Understanding;
}

export interface SpeechEvents {
  /** The whole transcript so far (not a delta). */
  onPartial: (text: string) => void;
  /** Loudness 0..1 for the glass mic. */
  onLevel: (level: number) => void;
  onEnd: (heard: Heard) => void;
  onError: (kind: SpeechErrorKind) => void;
  /**
   * The phone's own recognizer is listening, not live transcription. `tookOver`: the stream
   * failed before any words came back, so what was said until now is lost.
   */
  onPhoneRecognizer?: (tookOver: boolean) => void;
  /** Live transcription was told to stop; the last words are still on their way. */
  onStopping?: () => void;
}

export interface ListenOptions {
  /**
   * Ask the server to read the words too (the one mic). Off for voice fixes on the confirm
   * card: they go to the correction grammar, and a reading would cost an AI call for nothing.
   */
  understand?: boolean;
}

export interface Listening {
  /** Stop and deliver what was heard. */
  stop: () => void;
  /** Stop and throw it away. */
  cancel: () => void;
}

/**
 * Set when the stream failed and the phone's recognizer then wouldn't start outside a tap
 * (iOS). The next tap goes straight to it; the one after tries the stream again.
 */
let skipStreamOnce = false;

/** Tests only: forget that the stream failed. */
export function resetStreamHealth() {
  skipStreamOnce = false;
}

export function pickEngine(
  streamConfigured: boolean,
  hasRecognizer = getRecognizer() !== null,
): Engine {
  if (streamConfigured) return "stream";
  return hasRecognizer ? "browser" : "none";
}

// Sent as an input language (`en`, `ta`, `ta_en`, `hi`, `hi_en`), the socket also sends
// `understood`/`patch` after the final; the older values get the transcript only (server:
// speech/relay.py, D49). Hinglish has no older value: a transcript-only listen sends `hi_en`
// too, and ignores the reading that comes with it.
const STREAM_LANG: Record<SpeechLang, string> = {
  en: "en-IN",
  ta: "ta-IN",
  ta_en: "codemix",
  hi: "hi-IN",
  hi_en: "hi_en",
};
/** The rules answer comes in milliseconds; past this, ask over HTTP instead. */
const UNDERSTOOD_WAIT_MS = 3_000;
/**
 * How long to wait for the final words after the stop. On a slow connection they take several
 * seconds, and the live words shown until then are rough: giving up early keeps those.
 */
const FINAL_WAIT_MS = 10_000;
/** The AI check has a 2 s budget on the server (D51); past this, keep the rules answer. */
const CHECK_WAIT_MS = 5_000;
// The browser has no Tanglish or Hinglish model; Indian English copes best with mixed speech.
const BROWSER_LANG: Record<SpeechLang, string> = {
  en: "en-IN",
  ta: "ta-IN",
  ta_en: "en-IN",
  hi: "hi-IN",
  hi_en: "en-IN",
};

export function startListening(
  engine: Exclude<Engine, "none">,
  lang: SpeechLang,
  events: SpeechEvents,
  options: ListenOptions = {},
): Listening {
  if (engine === "stream") {
    if (!(skipStreamOnce && getRecognizer() !== null)) {
      return listenStream(lang, events, options.understand ?? false);
    }
    skipStreamOnce = false;
  }
  events.onPhoneRecognizer?.(false);
  return listenBrowser(lang, events);
}

/**
 * Collects `understood` and `patch` from the socket into an `Understanding`. Settles once:
 * on the patch, on an understood that needs no AI check, when the server closes, on a
 * timeout, or when the caller closes it; then `close` lets the socket go.
 */
export function awaitUnderstanding(close: () => void) {
  let got: UnderstandResult | null = null;
  let settled = false;
  let resolveFirst: (r: UnderstandResult | null) => void = () => {};
  let resolveLast: (r: Checked | null) => void = () => {};
  const first = new Promise<UnderstandResult | null>((r) => {
    resolveFirst = r;
  });
  const last = new Promise<Checked | null>((r) => {
    resolveLast = r;
  });
  const settle = (checked: Checked | null) => {
    if (settled) return;
    settled = true;
    clearTimeout(timer);
    resolveFirst(got);
    resolveLast(checked);
    close();
  };
  const asIs = () => settle(got && { result: got, changed: [] });
  let timer = window.setTimeout(asIs, UNDERSTOOD_WAIT_MS);

  return {
    understanding: { first, last, close: asIs } satisfies Understanding,
    understood: (result: UnderstandResult) => {
      if (settled || got) return;
      got = result;
      resolveFirst(result);
      clearTimeout(timer);
      if (!result.ai_pending) return asIs();
      timer = window.setTimeout(asIs, CHECK_WAIT_MS);
    },
    patched: (result: UnderstandResult, changed: string[]) => {
      if (settled) return;
      got ??= result;
      settle({ result, changed });
    },
    done: asIs,
  };
}

const wordCount = (t: string) => t.split(/\s+/).filter(Boolean).length;

function listenStream(lang: SpeechLang, events: SpeechEvents, understand: boolean): Listening {
  const ctx = createAudioContext(); // inside the tap, before any await
  const auto = new AutoStop(performance.now());
  let transcript = "";
  let mic: Mic | null = null;
  let over = false;
  let stopping = false;
  let waitTimer = 0;
  /** The browser engine, once the stream has handed over to it. */
  let fallback: Listening | null = null;

  /** Set at the final, when the server goes on to read the words on this socket. */
  let reading: ReturnType<typeof awaitUnderstanding> | null = null;

  const end = (reason: StopReason | "tap") => {
    if (over) return;
    over = true;
    clearInterval(ticker);
    clearTimeout(waitTimer);
    if (!reading) socket.close(); // else it closes once the reading is in
    events.onEnd({
      transcript: transcript.trim(),
      reason,
      ...(reading && { understanding: reading.understanding }),
    });
  };
  const fail = (kind: SpeechErrorKind) => {
    if (over) return;
    over = true;
    clearInterval(ticker);
    mic?.stop();
    socket.close();
    events.onError(kind);
  };

  const socket = openSttSocket(understand ? lang : STREAM_LANG[lang], {
    onPartial: (text) => {
      // Whisper re-reads the audio every few seconds and resends the partial, often with only
      // punctuation or capitals changed: only more words mean the lawyer is still talking
      // (the mic level covers the rest).
      if (wordCount(text) > wordCount(transcript)) auto.heard(performance.now());
      transcript = text;
      events.onPartial(text);
    },
    onFinal: (text) => {
      transcript = text || transcript;
      // The server reads only words it heard; with none there is nothing to wait for.
      if (understand && transcript.trim() && !over) {
        reading = awaitUnderstanding(() => socket.close());
      }
      end(pendingReason);
    },
    onError: () => {
      if (reading) return reading.done(); // after the final: keep the words, ask over HTTP
      if (transcript) end(pendingReason);
      else fallBack();
    },
    onUnderstood: (result) => reading?.understood(result),
    onPatch: (result, changed) => reading?.patched(result, changed),
    onDone: () => reading?.done(),
  });

  // The stream failed before any words came back. Keep listening with the phone's own
  // recognizer rather than ending on an error, unless the lawyer had already stopped.
  // On iOS the recognizer may refuse to start outside the tap; the next tap then goes
  // straight to it, because pickEngine skips the stream from now on.
  const fallBack = () => {
    if (over) return;
    if (stopping || getRecognizer() === null) return fail("network");
    over = true;
    clearInterval(ticker);
    mic?.stop();
    mic = null;
    socket.close();
    events.onPhoneRecognizer?.(true);
    fallback = listenBrowser(lang, {
      ...events,
      onError: (kind) => {
        // It wouldn't start outside the tap (iOS): start it inside the next one.
        if (kind !== "no-speech") skipStreamOnce = true;
        events.onError(kind);
      },
    });
  };

  let pendingReason: StopReason | "tap" = "tap";
  const stop = (reason: StopReason | "tap") => {
    // The auto-stop ticker keeps firing while we wait for the final: stop only once.
    if (over || stopping) return;
    stopping = true;
    pendingReason = reason;
    mic?.stop();
    mic = null;
    socket.finish();
    events.onStopping?.();
    // If the final never comes, keep what was heard rather than lose it. With nothing heard,
    // say the connection failed: an empty update would look like the lawyer said nothing.
    waitTimer = window.setTimeout(
      () => (transcript ? end(reason) : fail("network")),
      FINAL_WAIT_MS,
    );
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
    stop: () => (fallback ? fallback.stop() : stop("tap")),
    cancel: () => {
      over = true;
      clearInterval(ticker);
      clearTimeout(waitTimer);
      mic?.stop();
      reading?.done();
      socket.close();
      fallback?.cancel();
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
