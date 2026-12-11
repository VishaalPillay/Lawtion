import { CircleAlert, Keyboard, X } from "lucide-react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { type GlassControls, GlassMic } from "@/components/glass/GlassMic";
import { Dial } from "@/components/law/Dial";
import { FrostedPill } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import {
  type Engine,
  type Listening,
  SPEECH_LANGS,
  type SpeechErrorKind,
  type SpeechLang,
  savedSpeechLang,
  saveSpeechLang,
  startListening,
  type Understanding,
} from "@/lib/audio/speech";
import { gsap, reducedMotion, riseLetters, useMotion } from "@/lib/gsap";
import { tick } from "@/lib/haptics";
import { cn } from "@/lib/utils";
import { captureScene, clock } from "./captureScene";

const ERRORS: Record<SpeechErrorKind, string> = {
  permission:
    "LAWTION can't use the microphone. Allow it for this site in your browser settings, or type the update.",
  network: "Lost the connection while listening. Try again, or type the update.",
  "no-speech": "Didn't catch anything. Tap the mic and speak, or type the update.",
  other: "Voice isn't working here right now. Type the update instead.",
};

/** The glass mic's height and centre in scene units, and the camera's focal length. */
const MIC_HEIGHT = 0.94;
const MIC_CENTRE = -0.02;
const FOCAL = 1.9;
/** How fast the mic turns while listening, in radians a second: in a quiet room, and added at full voice. */
const SPIN_IDLE = 0.9;
const SPIN_LOUD = 3.4;

interface Fit {
  zoom: number;
  lift: number;
  /** Centre of the dial, as a share of the screen's height. */
  cy: number;
  /** Size of the dial in CSS pixels. */
  size: number;
}

/**
 * Where the camera must stand so the mic, drawn on a canvas behind the whole screen, sits
 * inside the dial at about 60% of its height. On screen the mic centre is
 * (MIC_CENTRE + lift) * FOCAL / zoom * h above the middle, and the mic is
 * MIC_HEIGHT * FOCAL / zoom * h tall.
 */
function fitTo(screen: DOMRect, dial: DOMRect): Fit {
  const h = Math.max(1, screen.height);
  const size = Math.min(dial.width, dial.height);
  const centre = dial.top - screen.top + dial.height / 2;
  const zoom = (MIC_HEIGHT * FOCAL * h) / (size * 0.6);
  const lift = ((h / 2 - centre) * zoom) / (FOCAL * h) - MIC_CENTRE;
  return { zoom, lift, cy: centre / h, size };
}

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
  /** `understanding` is the server's reading from the speech socket, when it sends one. */
  onHeard: (transcript: string, lang: SpeechLang, understanding?: Understanding) => void;
}

/** The words so far, the newest one lit in ember as it lands. */
function Words({ text }: { text: string }) {
  const words = text.trim().split(/\s+/);
  const last = words.pop();
  return (
    <p className="text-[24px] leading-[1.38] font-light tracking-[-0.015em] text-ink">
      {words.length > 0 && `${words.join(" ")} `}
      <span className="text-ember">{last}</span>
      <span
        aria-hidden="true"
        className="ml-1 inline-block h-[0.9em] w-[2px] translate-y-[0.12em] animate-pulse bg-ember"
      />
    </p>
  );
}

/**
 * Speak, the first step of the core flow. The glass mic stands in the middle of a stopwatch
 * dial: tap it and talk for about twenty seconds; the dial fills in ember one tick a second
 * and ripples with your voice, and it stops by itself when you pause. Your words write in
 * large above it, the newest one in ember. Typing is always one tap away.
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
  const [lang, setLang] = useState<SpeechLang>(savedSpeechLang);
  const [listening, setListening] = useState(false);
  const [partial, setPartial] = useState("");
  const [error, setError] = useState<SpeechErrorKind | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const session = useRef<Listening | null>(null);
  const startedAt = useRef(0);
  const level = useRef(0);
  const controls = useRef<GlassControls>({ zoom: 0.5, lift: -0.2, straighten: 0, level: 0 });
  const root = useRef<HTMLElement>(null);
  const dial = useRef<HTMLDivElement>(null);
  const [fit, setFit] = useState<Fit | null>(null);
  /** True once the entrance has landed: from then on a resize moves the camera straight. */
  const settled = useRef(false);
  const busy = understanding !== null;

  // Measure the dial and stand the camera so the mic fills it, again on every resize.
  useLayoutEffect(() => {
    const measure = () => {
      const screen = root.current?.getBoundingClientRect();
      const ring = dial.current?.querySelector("svg")?.getBoundingClientRect();
      if (!screen || !ring || ring.height === 0) return;
      const next = fitTo(screen, ring);
      setFit(next);
      if (settled.current) Object.assign(controls.current, { zoom: next.zoom, lift: next.lift });
    };
    measure();
    const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(measure) : null;
    if (root.current) observer?.observe(root.current);
    return () => observer?.disconnect();
  }, []);

  useEffect(() => () => session.current?.cancel(), []);

  // Arriving from Today's portal: the camera pulls back out of the mic head, the title rises
  // and the dial's ticks draw in round the glass. Reverted on unmount, so a remount (React's
  // StrictMode does one) starts again from the same place instead of from wherever it stopped.
  const ready = fit !== null;
  useMotion(root, () => {
    if (!fit) return;
    gsap.fromTo(
      controls.current,
      { zoom: 0.5, lift: -0.2 },
      {
        zoom: fit.zoom,
        lift: fit.lift,
        duration: 1.3,
        ease: "settle",
        onComplete: () => {
          settled.current = true;
        },
      },
    );
    const h1 = root.current?.querySelector("h1");
    if (h1) riseLetters(h1, 0.15);
    gsap.from("[data-tick]", {
      autoAlpha: 0,
      duration: 0.4,
      stagger: { each: 0.012, from: "start" },
      delay: 0.35,
      ease: "none",
    });
    gsap.from("[data-lift]", { y: 18, autoAlpha: 0, stagger: 0.1, delay: 0.3 });
  }, [ready]);

  // Under reduced motion there is no entrance: the camera simply stands where it belongs.
  useEffect(() => {
    if (!fit || !reducedMotion()) return;
    settled.current = true;
    Object.assign(controls.current, { zoom: fit.zoom, lift: fit.lift });
  }, [fit]);

  useEffect(() => {
    if (!listening) return;
    const t = window.setInterval(() => setElapsed(performance.now() - startedAt.current), 250);
    return () => clearInterval(t);
  }, [listening]);

  useEffect(() => {
    controls.current.straighten = busy ? 1 : 0;
  }, [busy]);

  // While the lawyer speaks, the mic turns on its stand, quicker as the voice rises. When they
  // stop, it carries on to the end of its half turn and comes to rest facing them.
  useEffect(() => {
    if (!listening || reducedMotion()) return;
    const c = controls.current;
    // Started again before it came to rest: pick the turn up from where it is.
    gsap.killTweensOf(c, "spin");
    let speed = 0;
    const turn = (_time: number, deltaMs: number) => {
      speed += (SPIN_IDLE + c.level * SPIN_LOUD - speed) * 0.08;
      c.spin = (c.spin ?? 0) + (speed * Math.min(deltaMs, 64)) / 1000;
    };
    gsap.ticker.add(turn);
    return () => {
      gsap.ticker.remove(turn);
      const from = c.spin ?? 0;
      const rest = Math.ceil(from / Math.PI) * Math.PI;
      // A settle ease leaves at about three times its average pace: match the turn it was in.
      const duration = Math.min(1.8, Math.max(0.5, (3 * (rest - from)) / Math.max(speed, 0.1)));
      gsap.to(c, {
        spin: rest,
        duration,
        ease: "settle",
        onComplete: () => {
          c.spin = 0;
        },
      });
    };
  }, [listening]);

  const label = clock(listening ? elapsed : 0);
  const scene = useMemo(
    () => captureScene(label, fit?.cy ?? 0.66, fit?.size ?? 320),
    [label, fit?.cy, fit?.size],
  );

  const setLevel = (value: number) => {
    level.current = value;
    controls.current.level = value;
  };

  const begin = () => {
    // Runs inside the tap: iOS only starts the mic and recognition from a user gesture.
    setError(null);
    setPartial("");
    setElapsed(0);
    startedAt.current = performance.now();
    setListening(true);
    tick();
    session.current = startListening(
      engine,
      lang,
      {
        onPartial: setPartial,
        onLevel: setLevel,
        onEnd: ({ transcript, understanding }) => {
          tick();
          session.current = null;
          setLevel(0);
          setListening(false);
          onHeard(transcript, lang, understanding);
        },
        onError: (kind) => {
          session.current = null;
          setLevel(0);
          setListening(false);
          setError(kind);
        },
      },
      { understand: true },
    );
  };

  const tap = () => {
    if (busy) return;
    if (listening) session.current?.stop();
    else begin();
  };

  const shown = understanding ?? partial;
  const seconds = listening ? Math.min(60, Math.floor(elapsed / 1000) + 1) : 0;

  return (
    <main
      ref={root}
      className="relative mx-auto flex min-h-svh max-w-md flex-col pt-[calc(env(safe-area-inset-top)+16px)] pb-[calc(env(safe-area-inset-bottom)+22px)]"
    >
      <GlassMic
        className="absolute inset-0"
        paintScene={scene}
        sceneKey={`${label}:${fit?.cy}:${fit?.size}`}
        controls={controls}
        roundness={0.2}
        fallback={
          <p
            aria-hidden="true"
            className="absolute inset-x-0 -translate-y-1/2 text-center font-dots text-[96px] leading-none font-semibold text-led"
            style={{ top: `${(fit?.cy ?? 0.66) * 100}%` }}
          >
            {label}
          </p>
        }
      />

      <div data-lift className="relative flex items-center justify-between gap-3 px-6">
        <FrostedPill
          onClick={onClose}
          aria-label="Close"
          className="w-11 shrink-0 justify-center border-pill-line px-0"
        >
          <X aria-hidden="true" className="size-5" />
        </FrostedPill>
        <Segmented
          label="Language you are speaking"
          options={SPEECH_LANGS}
          value={lang}
          onChange={(l) => {
            setLang(l);
            saveSpeechLang(l);
          }}
          className={listening || busy ? "pointer-events-none opacity-50" : undefined}
        />
      </div>

      <header className="relative mt-7 px-6">
        {/* Each heading is keyed: the first one's letters are split for the rise-in, so a
            change of state must replace the whole line, never patch text GSAP has moved. */}
        {busy ? (
          <h1 key="busy" className="text-[42px] leading-[1] font-extralight tracking-[-0.045em]">
            Understanding…
          </h1>
        ) : listening ? (
          <h1
            key="listening"
            className="flex items-center gap-3 text-[42px] leading-[1] font-extralight tracking-[-0.045em]"
          >
            <span aria-hidden="true" className="relative flex size-3">
              <span className="absolute inset-0 animate-ping-slow rounded-full bg-ember" />
              <span className="relative size-3 rounded-full bg-ember" />
            </span>
            Listening
          </h1>
        ) : chosen ? (
          <h1 key="case" className="text-[38px] leading-[1.02] font-extralight tracking-[-0.04em]">
            {chosen.title}
          </h1>
        ) : (
          <h1 key="idle" className="text-[42px] leading-[1] font-extralight tracking-[-0.045em]">
            speak the{" "}
            <em className="font-serif text-[46px] font-normal tracking-[-0.01em]">update.</em>
          </h1>
        )}
        <p data-lift className="mt-2 text-[15px] leading-[1.45] font-medium text-ink-dim">
          {busy
            ? "Reading it into the diary."
            : listening
              ? "Stops by itself when you pause."
              : chosen
                ? `${chosen.caseNumber} · ${chosen.courtHall}`
                : "The case, what happened, the next date, who does what."}
        </p>
      </header>

      <section
        aria-label="What you said"
        aria-live="polite"
        className={cn(
          "relative mt-5 min-h-[136px] px-6 transition-opacity duration-500",
          busy && "opacity-60",
        )}
      >
        {shown ? (
          <Words text={shown} />
        ) : (
          <p data-lift className="relative pl-8 text-[19px] leading-[1.5] text-ink-dim">
            <span
              aria-hidden="true"
              className="absolute -top-3 left-0 font-serif text-[56px] leading-none text-ember"
            >
              “
            </span>
            {listening
              ? "Listening…"
              : "For example: Ramesh versus Suresh, adjourned to eighteenth January for evidence. Client to bring the rent receipts."}
          </p>
        )}
        {(error || problem) && (
          <p
            role="alert"
            className="mt-3 flex gap-2 text-[15px] leading-[1.45] font-medium text-danger"
          >
            <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            {error ? ERRORS[error] : `${problem}. Your words are kept; try again or type.`}
          </p>
        )}
      </section>

      <div ref={dial} className="relative min-h-[300px] flex-1">
        <Dial
          seconds={seconds}
          level={listening ? level : undefined}
          className={cn(
            "pointer-events-none absolute top-1/2 left-1/2 size-[min(88vw,92%,400px)] -translate-x-1/2 -translate-y-1/2",
            busy && "animate-[spin_9s_linear_infinite]",
          )}
        />
        <button
          type="button"
          onClick={tap}
          disabled={busy}
          aria-label={listening ? "Stop and check" : "Start speaking"}
          aria-pressed={listening}
          className="absolute top-1/2 left-1/2 aspect-square w-[min(56vw,62%)] -translate-x-1/2 -translate-y-1/2 rounded-full focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
        />
      </div>

      <div data-lift className="relative flex items-center justify-between gap-3 px-6 pt-3">
        <p className="text-[15px] leading-[1.4] font-medium text-ink-dim">
          {busy ? "Hold on a second…" : listening ? "Tap the mic to stop" : "Tap the mic and speak"}
        </p>
        <FrostedPill
          disabled={busy}
          onClick={() => {
            session.current?.cancel();
            session.current = null;
            setListening(false);
            onType(partial);
          }}
          className="h-12 shrink-0 gap-2 border-pill-line pr-5 pl-4 disabled:opacity-50"
        >
          <Keyboard aria-hidden="true" className="size-[18px]" />
          Type instead
        </FrostedPill>
      </div>
    </main>
  );
}
