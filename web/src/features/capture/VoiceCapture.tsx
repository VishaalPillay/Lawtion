import { CircleAlert, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { type GlassControls, GlassMic } from "@/components/glass/GlassMic";
import { FrostedPill, SecondaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import {
  type Engine,
  type Listening,
  SPEECH_LANGS,
  type SpeechErrorKind,
  type SpeechLang,
  startListening,
} from "@/lib/audio/speech";
import { tick } from "@/lib/haptics";
import { clock, timerScene } from "./captureScene";

const LANG_KEY = "lawtion.speechLang.v1";

function savedLang(): SpeechLang {
  try {
    const v = window.localStorage.getItem(LANG_KEY);
    return v === "en" || v === "ta" || v === "mix" ? v : "mix";
  } catch {
    return "mix";
  }
}

const ERRORS: Record<SpeechErrorKind, string> = {
  permission:
    "LAWTION can't use the microphone. Allow it for this site in your browser settings, or type the update.",
  network: "Lost the connection while listening. Try again, or type the update.",
  "no-speech": "Didn't catch anything. Tap the mic and speak, or type the update.",
  other: "Voice isn't working here right now. Type the update instead.",
};

export interface ChosenCase {
  title: string;
  caseNumber: string;
  courtHall: string;
}

interface VoiceCaptureProps {
  engine: Exclude<Engine, "none">;
  chosen?: ChosenCase;
  /** The words being understood right now (after the lawyer stopped). */
  understanding: string | null;
  /** A failure from understanding, shown under the transcript. */
  problem: string | null;
  onClose: () => void;
  onType: (soFar: string) => void;
  onHeard: (transcript: string, lang: SpeechLang) => void;
}

/**
 * Speak (the first step of the core flow). The glass mic is the record button: tap, talk for
 * about ten seconds, and it stops by itself when you pause. The words appear as you speak.
 * Typing is always one tap away.
 */
export function VoiceCapture({
  engine,
  chosen,
  understanding,
  problem,
  onClose,
  onType,
  onHeard,
}: VoiceCaptureProps) {
  const [lang, setLang] = useState<SpeechLang>(savedLang);
  const [listening, setListening] = useState(false);
  const [partial, setPartial] = useState("");
  const [error, setError] = useState<SpeechErrorKind | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const session = useRef<Listening | null>(null);
  const startedAt = useRef(0);
  const controls = useRef<GlassControls>({ zoom: 2.8, lift: 0.04, straighten: 0, level: 0 });
  const busy = understanding !== null;

  useEffect(() => () => session.current?.cancel(), []);

  useEffect(() => {
    if (!listening) return;
    const t = window.setInterval(() => setElapsed(performance.now() - startedAt.current), 250);
    return () => clearInterval(t);
  }, [listening]);

  useEffect(() => {
    controls.current.straighten = busy ? 1 : 0;
  }, [busy]);

  const label = clock(listening ? elapsed : 0);
  const scene = useMemo(() => timerScene(label), [label]);

  const begin = () => {
    // Runs inside the tap: iOS only starts the mic and recognition from a user gesture.
    setError(null);
    setPartial("");
    setElapsed(0);
    startedAt.current = performance.now();
    setListening(true);
    tick();
    session.current = startListening(engine, lang, {
      onPartial: setPartial,
      onLevel: (level) => {
        controls.current.level = level;
      },
      onEnd: ({ transcript }) => {
        tick();
        session.current = null;
        controls.current.level = 0;
        setListening(false);
        onHeard(transcript, lang);
      },
      onError: (kind) => {
        session.current = null;
        controls.current.level = 0;
        setListening(false);
        setError(kind);
      },
    });
  };

  const tap = () => {
    if (busy) return;
    if (listening) session.current?.stop();
    else begin();
  };

  const shown = understanding ?? partial;
  const title = busy
    ? "Understanding…"
    : listening
      ? "Listening"
      : (chosen?.title ?? "Speak the update");
  const subtitle = listening
    ? "Stops by itself when you pause."
    : chosen
      ? `${chosen.caseNumber} · ${chosen.courtHall}`
      : "Say the case, what happened, the next date and who has to do what.";

  return (
    <main className="mx-auto flex min-h-svh max-w-md flex-col pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+24px)]">
      <div className="flex items-center justify-between gap-3 px-6">
        <FrostedPill
          onClick={onClose}
          aria-label="Close"
          className="w-11 shrink-0 justify-center border-line px-0"
        >
          <X aria-hidden="true" className="size-5" />
        </FrostedPill>
        <Segmented
          label="Language you are speaking"
          options={SPEECH_LANGS}
          value={lang}
          onChange={(l) => {
            setLang(l);
            try {
              window.localStorage.setItem(LANG_KEY, l);
            } catch {
              // per-device convenience only
            }
          }}
          className={listening || busy ? "pointer-events-none opacity-60" : undefined}
        />
      </div>

      <div className="mt-5 flex flex-col gap-1 px-6">
        <h1 className="text-[34px] leading-[1.1] font-display tracking-[-0.01em]">{title}</h1>
        <p className="text-[15px] leading-[1.45] font-medium text-ink-dim">{subtitle}</p>
      </div>

      <section
        aria-label="What you said"
        aria-live="polite"
        className="mx-6 mt-5 flex min-h-32 flex-col gap-2 rounded-[28px] bg-surface p-6"
      >
        {shown ? (
          <p className="text-[21px] leading-[1.5]">{shown}</p>
        ) : (
          <p className="text-[17px] leading-[1.5] text-ink-dim">
            {listening
              ? "Listening…"
              : "For example: “Ramesh versus Suresh, adjourned to eighteenth January for evidence. Client to bring the rent receipts.”"}
          </p>
        )}
        {(error || problem) && (
          <p role="alert" className="flex gap-2 text-[15px] leading-[1.45] font-medium text-danger">
            <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            {error ? ERRORS[error] : `${problem}. Your words are kept; try again or type.`}
          </p>
        )}
      </section>

      <div className="relative mt-2 h-[min(262px,34svh)] shrink-0">
        <GlassMic
          className="absolute inset-0"
          paintScene={scene}
          sceneKey={label}
          controls={controls}
          fallback={
            <p
              aria-hidden="true"
              className="absolute inset-x-0 top-1/3 text-center text-[96px] leading-none font-light tracking-[-0.05em]"
            >
              {label}
            </p>
          }
        />
        <button
          type="button"
          onClick={tap}
          disabled={busy}
          aria-label={listening ? "Stop and check" : "Start speaking"}
          aria-pressed={listening}
          className="absolute top-1/2 left-1/2 h-[78%] w-[46%] -translate-x-1/2 -translate-y-1/2 rounded-full focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
        />
      </div>

      <div className="mt-auto flex flex-col gap-3 px-6 pt-2">
        <p className="text-center text-[15px] leading-[1.45] font-medium text-ink-dim">
          {busy
            ? "Reading it into the diary…"
            : listening
              ? "Tap the mic to stop and check"
              : "Tap the mic and speak"}
        </p>
        <SecondaryButton
          disabled={busy}
          onClick={() => {
            session.current?.cancel();
            session.current = null;
            setListening(false);
            onType(partial);
          }}
        >
          Type instead
        </SecondaryButton>
      </div>
    </main>
  );
}
