/**
 * The browser's own speech recognition (Web Speech API): LAWTION's zero-key voice path.
 * Works in Android Chrome and the iOS Safari tab; unreliable in installed iOS PWAs, which is
 * why it is the fallback and typing is always one tap away (ARCHITECTURE D4).
 */

// TypeScript's DOM lib has the result types but not the recognizer itself.
export interface Recognizer {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((e: SpeechRecognitionEvent) => void) | null;
  onerror: ((e: SpeechRecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type RecognizerCtor = new () => Recognizer;

export function getRecognizer(): RecognizerCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as {
    SpeechRecognition?: RecognizerCtor;
    webkitSpeechRecognition?: RecognizerCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

/** Whole transcript so far: every final result, then whatever is still being heard. */
export function transcriptOf(results: SpeechRecognitionResultList): string {
  let finals = "";
  let interim = "";
  for (let i = 0; i < results.length; i++) {
    const r = results[i];
    const text = r?.[0]?.transcript ?? "";
    if (r?.isFinal) finals += `${text} `;
    else interim += text;
  }
  return `${finals}${interim}`.replace(/\s+/g, " ").trim();
}
