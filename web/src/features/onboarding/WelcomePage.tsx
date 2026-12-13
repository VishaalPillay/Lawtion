import { useNavigate } from "@tanstack/react-router";
import { type PointerEvent, useEffect, useMemo, useRef, useState } from "react";
import { type GlassControls, GlassMic } from "@/components/glass/GlassMic";
import { Logo } from "@/components/law/BandsMark";
import { useDiary } from "@/features/diary/diary";
import { homeScene } from "@/features/today/homeScene";
import { gsap, reducedMotion } from "@/lib/gsap";
import { clamp01, smoothstep } from "@/lib/motion";
import { holdScroll } from "@/lib/smoothScroll";
import { useFlight } from "./flight";
import { markOnboarded } from "./onboarding";
import { SwipeCue } from "./SwipeCue";
import { paintWelcomeScene, WORDMARK, WORDMARK_BASELINE } from "./welcomeScene";

/** Camera distance at rest, and Style 2's 8x push into the glass. */
const START_ZOOM = 5;
/** Lifts the mic so it stands over the top half of the wordmark. */
const START_LIFT = 0.26;
/** At the end of the portal the grille head (0.2 above the mic's origin) is dead centre. */
const PORTAL_LIFT = -0.2;

/** Let go after pulling this far up (or flicked this fast, px per ms) and it goes in. */
const FAR = 70;
const FAST = 0.4;
/** Seconds from standing to just before the glass, then on through it at the same speed. */
const APPROACH_S = 1.05;
const THROUGH_S = 0.2;
/** Camera distance once the glass has gone by and only the scene is ahead. */
const PAST = 0.13;

/** How far into the mic a full-height pull reaches while the finger is still down. */
const PULL_REACH = 0.8;

/** How far in the welcome's own backdrop starts to clear, and how long it takes. */
const CLEAR_AT = 0.45;
const CLEAR_S = 0.3;
/** If Today is still loading by then, the mic drifts at this share of its speed until it is in. */
const DRIFT = 0.1;

/**
 * First open: one screen. The glass mic stands over the wordmark; swiping up pulls the camera
 * into the mic, following the finger, and letting go flies it all the way through. Today is
 * opened underneath at once (`onEnter`), the backdrop clears while the mic fills the screen,
 * and as its glass goes by Today is already there behind it. A tap on the cue or a scroll does
 * the same. Let go early and it settles back. Under reduced motion it goes straight to Today.
 */
export function Welcome({ onEnter }: { onEnter: () => void }) {
  const controls = useRef<GlassControls>({
    zoom: START_ZOOM,
    lift: START_LIFT,
    straighten: 0,
    level: 0,
    backdrop: 1,
  });
  const flying = useFlight((s) => s.phase !== "none");
  /** The backdrop is gone: the glass bends Today's glow from here, not the wordmark. */
  const [cleared, setCleared] = useState(false);
  const todayScene = useMemo(() => homeScene(), []);
  const ground = useRef<HTMLDivElement>(null);
  const word = useRef<HTMLHeadingElement>(null);
  const copy = useRef<HTMLDivElement>(null);
  /** How far into the mic the camera is, 0 to 1. */
  const depth = useRef({ p: 0 });
  const press = useRef<{ y: number; at: number } | null>(null);
  const going = useRef(false);
  const flight = useRef<gsap.core.Timeline | null>(null);
  /** Lets Today scroll again: the swipe or scroll that came in here must not move it too. */
  const release = useRef<(() => void) | null>(null);

  useEffect(() => {
    const d = depth.current;
    const c = controls.current;
    return () => {
      release.current?.();
      flight.current?.kill();
      gsap.killTweensOf([d, c]);
      going.current = false;
      useFlight.setState({ phase: "none" });
    };
  }, []);

  const show = () => {
    const { p } = depth.current;
    const c = controls.current;
    c.zoom = START_ZOOM * 8 ** -p;
    c.lift = START_LIFT + (PORTAL_LIFT - START_LIFT) * smoothstep(0, 0.8, p);
    c.straighten = smoothstep(0, 0.4, p);
    if (copy.current) {
      copy.current.style.opacity = String(1 - smoothstep(0, 0.3, p));
      copy.current.style.transform = `translateY(${-60 * p}px)`;
    }
  };

  const enter = (byWheel = false) => {
    if (going.current) return;
    going.current = true;
    release.current = holdScroll(byWheel);
    if (reducedMotion()) {
      onEnter();
      return;
    }
    useFlight.setState({ phase: "flying", homeReady: false });
    onEnter();
    gsap.killTweensOf(depth.current);
    const c = controls.current;
    let drifting = false;
    const opened = () => useFlight.getState().phase === "open";
    const clear = () => {
      useFlight.setState({ phase: "open" });
      const tl = flight.current;
      if (tl) gsap.killTweensOf(tl);
      tl?.timeScale(1);
      gsap.to(c, {
        backdrop: 0,
        duration: CLEAR_S,
        ease: "none",
        onUpdate: () => {
          const left = String(c.backdrop);
          if (ground.current) ground.current.style.opacity = left;
          if (word.current) word.current.style.opacity = left;
        },
        onComplete: () => {
          setCleared(true);
          tl?.resume();
        },
      });
    };
    // It gathers speed up to the glass and keeps that speed through it, so it never stops inside.
    flight.current = gsap
      .timeline()
      .to(depth.current, {
        p: 1,
        duration: APPROACH_S * (1 - depth.current.p),
        ease: "power1.in",
        onUpdate: () => {
          show();
          if (depth.current.p < CLEAR_AT || opened()) return;
          if (useFlight.getState().homeReady) clear();
          else if (!drifting) {
            drifting = true;
            gsap.to(flight.current, { timeScale: DRIFT, duration: 0.3, ease: "power1.out" });
          }
        },
      })
      .call(() => {
        // Long enough: go through now, and Today comes in when it can.
        if (!opened()) clear();
        // Never through the glass with the welcome still behind it.
        if (c.backdrop !== 0) flight.current?.pause();
      })
      .to(c, { zoom: PAST, duration: THROUGH_S, ease: "none" })
      .call(() => useFlight.setState({ phase: "none" }));
  };

  const onPointerDown = (e: PointerEvent) => {
    if (going.current || !e.isPrimary || e.button !== 0) return;
    gsap.killTweensOf(depth.current);
    press.current = { y: e.clientY, at: e.timeStamp };
  };
  const onPointerMove = (e: PointerEvent) => {
    if (!press.current || !e.isPrimary || going.current || reducedMotion()) return;
    depth.current.p = clamp01((press.current.y - e.clientY) / window.innerHeight) * PULL_REACH;
    show();
  };
  const onPointerUp = (e: PointerEvent) => {
    const from = press.current;
    if (!from || !e.isPrimary) return;
    press.current = null;
    const up = from.y - e.clientY;
    const speed = up / Math.max(1, e.timeStamp - from.at);
    if (e.type === "pointerup" && (up > FAR || (up > 24 && speed > FAST))) enter();
    else gsap.to(depth.current, { p: 0, duration: 0.5, ease: "settle", onUpdate: show });
  };

  return (
    <main
      // Once it is flying it is only a picture over Today, which is already the live screen.
      inert={flying}
      // touch-none: the swipe is ours, so the phone must not take it for a scroll or a bounce.
      className="fixed inset-x-0 top-0 z-[60] mx-auto h-svh touch-none overflow-hidden select-none inert:pointer-events-none md:max-w-md"
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onWheel={(e) => {
        if (e.deltaY > 8) enter(true);
      }}
    >
      <div ref={ground} aria-hidden="true" className="absolute inset-0 bg-ground" />
      <GlassMic
        className="absolute inset-0"
        paintScene={cleared ? todayScene : paintWelcomeScene}
        sceneKey={`${cleared}`}
        controls={controls}
        seeThrough
        fallback={
          <h1
            ref={word}
            className="absolute inset-x-0 text-center leading-none font-light tracking-[-0.04em] text-type-giant"
            style={{
              top: `calc(${WORDMARK_BASELINE * 100}% - 0.8em)`,
              fontSize: "min(25vw, 20svh)",
            }}
          >
            {WORDMARK}
          </h1>
        }
      />

      <div
        ref={copy}
        className="pointer-events-none absolute inset-0 flex flex-col justify-between px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+24px)]"
      >
        <header className="flex min-h-12 items-center">
          <Logo />
        </header>

        <div className="pointer-events-auto flex animate-lift-in flex-col gap-5">
          {/* Smaller on a short phone, so it stays clear of the wordmark. */}
          <p className="text-[21px] leading-[1.45] [@media(max-height:640px)]:text-[16px]">
            Your voice munshi for the district court. Speak after the hearing, check what it heard,
            send your client the update.
          </p>
          <SwipeCue onTap={() => enter()} />
        </div>
      </div>
    </main>
  );
}

/** Drawn by the root layout, not the /welcome route, so it outlives the change to Today. */
export function WelcomeScreen() {
  const navigate = useNavigate();
  // Loaded while the welcome is read (a first visit also gets its demo diary here), so Today
  // is ready behind the mic however slow the network is.
  useDiary();
  return (
    <Welcome
      onEnter={() => {
        markOnboarded();
        void navigate({ to: "/", replace: true });
      }}
    />
  );
}
