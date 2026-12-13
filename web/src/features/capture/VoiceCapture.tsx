import { Check, ChevronDown, ChevronLeft, CircleAlert, Keyboard } from "lucide-react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { type GlassControls, GlassMic } from "@/components/glass/GlassMic";
import { Dial } from "@/components/law/Dial";
import { FrostedPill } from "@/components/ui/PillButton";
import { Sheet } from "@/components/ui/Sheet";
import {
  type Engine,
  type Listening,
  SPEECH_LANGS,
  type SpeechErrorKind,
  type SpeechLang,
  savedSpeechLang,
  saveSpeechLang,
  speechLangLabel,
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
/** How long "Starting again in …" stays before the usual line comes back, in ms. */
const AGAIN_MS = 2200;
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
  /** Start listening as soon as the screen opens, without waiting for a tap on the mic. */
  listenNow?: boolean;
  onClose: () => void;
  onType: (soFar: string) => void;
  /** `understanding` is the server's reading from the speech socket, when it sends one. */
  onHeard: (transcript: string, lang: SpeechLang, understanding?: Understanding) => void;
}

/** The words so far, the newest one lit in ember as it lands. */
/** One line of the words, in px: the box is sized in whole lines of this. */
const LINE = 33;

/**
 * The words as they come, newest in ember. When there are more than fit, only the last
 * `lines` whole lines show (never half a line cut at the top), and the first of them fades a
 * little to say there is more above.
 */
function Words({ text, lines }: { text: string; lines: number | null }) {
  const words = text.trim().split(/\s+/);
  const last = words.pop();
  const box = useRef<HTMLDivElement>(null);
  const [more, setMore] = useState(false);
  useLayoutEffect(() => {
    const el = box.current;
    setMore(!!el && lines !== null && el.scrollHeight > el.clientHeight + 1);
  });
  return (
    <div
      ref={box}
      className={cn(
        "flex flex-col justify-end overflow-hidden",
        more &&
          lines !== null &&
          lines > 1 &&
          "[mask-image:linear-gradient(to_bottom,rgb(0_0_0/0.3),black_33px)]",
      )}
      style={lines === null ? undefined : { maxHeight: lines * LINE }}
    >
      <p className="shrink-0 text-[24px] leading-[33px] font-light tracking-[-0.015em] text-ink">
        {words.length > 0 && `${words.join(" ")} `}
        <span className="text-ember">{last}</span>
        <span
          aria-hidden="true"
          className="ml-1 inline-block h-[0.9em] w-[2px] translate-y-[0.12em] animate-pulse bg-ember"
        />
      </p>
    </div>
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
  listenNow = false,
  onClose,
  onType,
  onHeard,
}: VoiceCaptureProps) {
  const [lang, setLang] = useState<SpeechLang>(savedSpeechLang);
  const [listening, setListening] = useState(false);
  const [partial, setPartial] = useState("");
  const [error, setError] = useState<SpeechErrorKind | null>(null);
  const [elapsed, setElapsed] = useState(0);
  /** Stopped, and waiting for the last words to come back. */
  const [finishing, setFinishing] = useState(false);
  /** Set while the phone's own recognizer is listening instead of live transcription. */
  const [phone, setPhone] = useState<"only" | "took-over" | null>(null);
  /** Set for a moment after the language changed mid-listen: the mic started again in it. */
  const [again, setAgain] = useState<SpeechLang | null>(null);
  /** Bumped on each restart: the dial runs its comet round once. */
  const [rearm, setRearm] = useState(0);
  /** The language sheet is open. */
  const [choosing, setChoosing] = useState(false);
  /** It opened while the mic was listening: the language picked starts it again. */
  const resume = useRef(false);
  const againTimer = useRef(0);
  const subtitle = useRef<HTMLParagraphElement>(null);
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
    // Letters rise out of their line for a word heading. "Listening" (opened already
    // listening, from the tab bar) carries its recording light, which splitting would tear
    // from the word, so it lifts in whole with the rest instead.
    const h1 = root.current?.querySelector("h1:not([data-lift])");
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

  /** Start listening, in `speaking` (the chosen language unless a new one was just picked). */
  const begin = (speaking: SpeechLang = lang) => {
    // Runs inside the tap: iOS only starts the mic and recognition from a user gesture.
    setError(null);
    setAgain(null);
    setPhone(null);
    setFinishing(false);
    setPartial("");
    setElapsed(0);
    startedAt.current = performance.now();
    setListening(true);
    tick();
    session.current = startListening(
      engine,
      speaking,
      {
        onPartial: setPartial,
        onLevel: setLevel,
        onPhoneRecognizer: (tookOver) => setPhone(tookOver ? "took-over" : "only"),
        onStopping: () => setFinishing(true),
        onEnd: ({ transcript, understanding }) => {
          tick();
          session.current = null;
          setLevel(0);
          setListening(false);
          onHeard(transcript, speaking, understanding);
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

  // Opened from the tab bar's mic: listen straight away. The tap that opened this screen is
  // only a moment old, so iOS still counts it as the gesture that may start the mic; if the
  // phone refuses anyway, the usual message asks for a tap. StrictMode's second mount cancels
  // the first session and starts this one again, which is what a fresh screen should do.
  const listenOnOpen = useRef(listenNow);
  const beginRef = useRef(begin);
  beginRef.current = begin;
  useEffect(() => {
    if (listenOnOpen.current) beginRef.current();
  }, []);

  /**
   * The mic started again in another language. Three cues, all at once and done within a
   * second: an ember comet runs once round the dial (the stopwatch re-arming, back to 00:00),
   * the glass mic makes a quick half turn as if to face the new language, and the line under
   * the heading says "Starting again in தமிழ்." for a couple of seconds.
   */
  const restarted = (l: SpeechLang) => {
    setRearm((n) => n + 1);
    setAgain(l);
    window.clearTimeout(againTimer.current);
    againTimer.current = window.setTimeout(() => setAgain(null), AGAIN_MS);
    if (reducedMotion()) return;
    const c = controls.current;
    gsap.to(c, { spin: (c.spin ?? 0) + Math.PI, duration: 0.8, ease: "settle", overwrite: "auto" });
  };

  useEffect(() => () => window.clearTimeout(againTimer.current), []);

  const openLanguages = () => {
    // Words heard so far would come out garbled in another language, and the mic must not
    // stop on a pause and send them while the lawyer is choosing: stop listening first.
    resume.current = listening;
    if (listening) {
      session.current?.cancel();
      session.current = null;
      setLevel(0);
      setListening(false);
    }
    setChoosing(true);
  };

  const pick = (l: SpeechLang) => {
    setChoosing(false);
    setLang(l);
    saveSpeechLang(l);
    // Opened mid-listen: start again in the language picked. This tap starts the mic, as
    // iOS needs.
    if (resume.current) {
      resume.current = false;
      begin(l);
      restarted(l);
    }
  };

  // The line under the heading rises in whenever what it says changes (not on the first
  // paint: the entrance already lifts it in).
  const tookOver = phone === "took-over";
  const line = busy
    ? "busy"
    : listening
      ? finishing
        ? "finishing"
        : tookOver
          ? "took-over"
          : again
            ? `again:${again}`
            : "listening"
      : "idle";
  const firstLine = useRef(line);
  useEffect(() => {
    if (line === firstLine.current) return;
    firstLine.current = "";
    if (!subtitle.current || reducedMotion()) return;
    gsap.fromTo(
      subtitle.current,
      { y: 10, autoAlpha: 0 },
      { y: 0, autoAlpha: 1, duration: 0.45, ease: "settle", overwrite: true },
    );
  }, [line]);

  const tap = () => {
    if (busy) return;
    if (listening) session.current?.stop();
    else begin();
  };

  const shown = understanding ?? partial;

  // How many whole lines of words fit above the dial, after room for a problem line.
  const wordsBox = useRef<HTMLElement>(null);
  const alertLine = useRef<HTMLParagraphElement>(null);
  const [lines, setLines] = useState<number | null>(null);
  const hasAlert = !!(error || problem);
  // biome-ignore lint/correctness/useExhaustiveDependencies: re-measure when the alert comes or goes.
  useLayoutEffect(() => {
    const box = wordsBox.current;
    if (!box) return;
    const measure = () => {
      if (box.clientHeight === 0) return setLines(null); // not laid out (tests)
      const alert = alertLine.current ? alertLine.current.offsetHeight + 12 : 0;
      setLines(Math.max(1, Math.floor((box.clientHeight - 16 - alert) / LINE)));
    };
    measure();
    if (typeof ResizeObserver !== "function") return;
    const watch = new ResizeObserver(measure);
    watch.observe(box);
    if (alertLine.current) watch.observe(alertLine.current);
    return () => watch.disconnect();
  }, [hasAlert]);
  const seconds = listening ? Math.min(60, Math.floor(elapsed / 1000) + 1) : 0;

  return (
    <main
      ref={root}
      className="relative mx-auto flex h-svh max-w-md flex-col overflow-hidden pt-[calc(env(safe-area-inset-top)+16px)] pb-[calc(env(safe-area-inset-bottom)+22px)]"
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
          aria-label="Back"
          className="size-[54px] shrink-0 justify-center border-pill-line px-0"
        >
          <ChevronLeft aria-hidden="true" className="size-6" />
        </FrostedPill>
        <FrostedPill
          onClick={openLanguages}
          disabled={busy}
          aria-label={`Language: ${speechLangLabel(lang)}`}
          aria-haspopup="dialog"
          className="h-[54px] gap-2 border-pill-line pr-4 pl-5 text-[16px] disabled:opacity-50"
        >
          {speechLangLabel(lang)}
          <ChevronDown aria-hidden="true" className="size-[18px] opacity-60" />
        </FrostedPill>
      </div>

      <header className="relative mt-7 px-6 text-center">
        {/* Each heading is keyed: the first one's letters are split for the rise-in, so a
            change of state must replace the whole line, never patch text GSAP has moved. */}
        {busy ? (
          <h1 key="busy" className="text-[42px] leading-[1] font-extralight tracking-[-0.045em]">
            Understanding…
          </h1>
        ) : listening ? (
          <h1
            key="listening"
            data-lift
            className="flex items-center justify-center gap-3 text-[42px] leading-[1] font-extralight tracking-[-0.045em]"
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
        <p
          ref={subtitle}
          data-lift
          aria-live="polite"
          className="mt-2 text-[15px] leading-[1.45] font-medium text-balance text-ink-dim"
        >
          {busy ? null : listening && finishing ? (
            "Getting your last words…"
          ) : listening && tookOver ? (
            <span className="text-caution">
              Live transcription didn't connect, so this phone's own is listening. It is less
              accurate: say it again from the start.
            </span>
          ) : listening && again ? (
            <>
              Starting again in <span className="text-ember">{speechLangLabel(again)}</span>.
            </>
          ) : listening && phone ? (
            "This phone's own speech recognition is listening. Stops when you pause."
          ) : listening ? (
            "Stops by itself when you pause."
          ) : chosen ? (
            [chosen.caseNumber, chosen.courtHall].filter(Boolean).join(" · ")
          ) : null}
        </p>
      </header>

      {/* The dial sits centred between the heading and the typing button, two equal spaces
          round it. The space above holds the words and any problem: centred while they fit,
          the newest line kept in view once they don't. Neither space changes size as the
          lawyer talks, so the dial (and the glass mic fitted inside it) never jumps. On a
          short phone the space below gives way first, then the dial, so a problem always
          has room for three lines. */}
      <div className="relative flex min-h-0 flex-1 flex-col">
        <section
          ref={wordsBox}
          aria-label="What you said"
          aria-live="polite"
          className={cn(
            "flex flex-[1_1_96px] flex-col overflow-hidden px-6 py-2 text-center transition-opacity duration-500",
            // A problem needs its two lines plus one line of words: the dial gives way.
            hasAlert ? "min-h-[124px]" : "min-h-[84px]",
            busy && "opacity-60",
          )}
        >
          <div className="my-auto">
            {shown && <Words text={shown} lines={lines} />}
            {hasAlert && (
              <p
                ref={alertLine}
                role="alert"
                className={cn(
                  "text-[15px] leading-[1.45] font-medium text-balance text-danger",
                  shown && "mt-3",
                )}
              >
                <CircleAlert
                  aria-hidden="true"
                  className="mr-1.5 inline size-4 -translate-y-px align-middle"
                />
                {error ? ERRORS[error] : `${problem}. Your words are kept; try again or type.`}
              </p>
            )}
          </div>
        </section>

        <div
          ref={dial}
          className="relative mx-auto aspect-square min-h-0 w-[min(88vw,400px)] shrink"
        >
          <Dial
            seconds={seconds}
            rearm={rearm}
            level={listening ? level : undefined}
            className={cn(
              "pointer-events-none absolute inset-0 size-full",
              busy && "animate-[spin_9s_linear_infinite]",
            )}
          />
          <button
            type="button"
            onClick={tap}
            disabled={busy}
            aria-label={listening ? "Stop and check" : "Start speaking"}
            aria-pressed={listening}
            className="absolute top-1/2 left-1/2 aspect-square h-[64%] -translate-x-1/2 -translate-y-1/2 rounded-full focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
          />
        </div>

        <div aria-hidden="true" className="min-h-0 flex-[1_4_96px]" />
      </div>

      <div data-lift className="relative flex justify-center px-6 pt-3">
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

      <Sheet
        open={choosing}
        title="Language you are speaking"
        heading={
          <>
            speaking <em className="font-serif font-normal">in</em>
          </>
        }
        onClose={() => {
          setChoosing(false);
          resume.current = false;
        }}
      >
        <div
          role="radiogroup"
          aria-label="Language you are speaking"
          className="mt-3 border-t border-line"
        >
          {SPEECH_LANGS.map((o) => {
            const on = o.value === lang;
            return (
              // biome-ignore lint/a11y/useSemanticElements: rows that pick at once, like the segmented pill.
              <button
                key={o.value}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => pick(o.value)}
                className="flex min-h-14 w-full items-center gap-3 border-b border-line text-left active:bg-ink/5"
              >
                <span className="flex flex-1 items-baseline gap-2.5">
                  <span className="text-[21px] leading-[1.2] font-light tracking-[-0.01em]">
                    {o.label}
                  </span>
                  {o.name && <span className="text-[15px] font-medium text-ink-dim">{o.name}</span>}
                </span>
                {on && <Check aria-hidden="true" className="size-5 text-ember" />}
              </button>
            );
          })}
        </div>
      </Sheet>
    </main>
  );
}
