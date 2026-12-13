import { Link, useNavigate } from "@tanstack/react-router";
import { format } from "date-fns";
import { ArrowRight, ChevronUp, Mic, Settings } from "lucide-react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { type GlassControls, GlassMic } from "@/components/glass/GlassMic";
import { Logo } from "@/components/law/BandsMark";
import { useStage } from "@/components/layout/stage";
import { WordmarkFooter } from "@/components/layout/WordmarkFooter";
import { briefingDayName } from "@/features/briefing/BriefingPage";
import { type Diary, useDiary } from "@/features/diary/diary";
import { useFlight } from "@/features/onboarding/flight";
import { InstallCard } from "@/features/settings/InstallApp";
import { warmAudio } from "@/lib/audio/mic";
import { gsap, reducedMotion, riseLetters, ScrollTrigger, useMotion } from "@/lib/gsap";
import type { OutboxItem } from "@/lib/offline/db";
import { useOnline } from "@/lib/offline/network";
import { useOutbox } from "@/lib/offline/outbox";
import { scrollToTarget } from "@/lib/smoothScroll";
import { cn } from "@/lib/utils";
import { CourtBoard } from "./CourtBoard";
import { courtDays, useNow } from "./courtDays";
import { DuesSlip } from "./DuesSlip";
import { homeScene } from "./homeScene";
import { NextBoard } from "./NextBoard";
import { WaitingSlip } from "./WaitingSlip";

/** How much of the sheet peeks over the bottom of the stage (its title shows above the tab bar). */
const PEEK = 142;

/** The glass mic's size in scene units: head top to base, and its centre's offset. */
const MIC_HEIGHT = 0.94;
const MIC_CENTRE = -0.02;
/** The shader's focal length (see `shader.ts`: rd = normalize(vec3(sp, -1.9))). */
const FOCAL = 1.9;

type Fit = { zoom: number; lift: number; top: number; px: number };

/**
 * Where the glass stands at rest: as big as fits between the header and the headline (at
 * most 38% of the stage, so the board under it has room), centred in that room. Returns the
 * camera zoom and lift for it.
 */
function fitMic(h: number, top: number, bottom: number): Fit {
  const room = Math.max(140, bottom - top);
  const px = Math.min(room * 0.94, h * 0.38);
  const zoom = (MIC_HEIGHT * FOCAL * h) / px;
  const centre = (top + bottom) / 2;
  const lift = ((h / 2 - centre) * zoom) / (FOCAL * h) - MIC_CENTRE;
  return { zoom, lift, top: centre - px / 2, px };
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** The headline over the board: when the next court day is and how many hearings it has. */
function headline(count: number, inDays: number | null): [string, string] {
  if (inDays === null) return ["no hearings", "listed."];
  const when = inDays === 0 ? "today." : inDays === 1 ? "tomorrow." : `in ${inDays} days.`;
  if (count > 1) return [`${count} hearings`, when];
  return [inDays === 0 ? "your hearing is" : "next hearing", when];
}

/**
 * Today, the home screen. The glass mic is the home (one screen, one mic): it stands on the
 * black stage, and under it the next hearing is set like the display board outside a court
 * hall (day, hall, item, then the case). Tapping the mic flies the camera into it on the way
 * to recording, which starts listening by itself. The court days and their cause list are a
 * sheet that peeks at the bottom and slides up over the stage; as it does, the glass pulls
 * back and dims.
 */
export function TodayView({
  diary,
  now,
  waiting = [],
  online = true,
}: {
  diary: Diary;
  now: Date;
  /** Updates kept on this phone while offline, waiting to be checked. */
  waiting?: OutboxItem[];
  online?: boolean;
}) {
  const navigate = useNavigate();
  const setMicInView = useStage((s) => s.setMicInView);
  const days = courtDays(diary.cases, now);
  const next = days.find((d) => d.count > 0);
  const focus = next?.halls[0]?.cases[0];
  const ahead = days.reduce((n, d) => n + d.count, 0);
  const open = diary.tasks.filter((t) => !t.done).length;
  const [plain, serif] = headline(next?.count ?? 0, next?.inDays ?? null);
  const day = briefingDayName(now);

  // The stage waits for its fonts (all bundled, so this is quick): the headline's wrap decides
  // how big the glass can stand, and the number behind it is set in Doto.
  const [fontsReady, setFontsReady] = useState(false);
  useEffect(() => {
    let live = true;
    const fonts = document.fonts;
    const loaded = fonts
      ? Promise.all([fonts.load('600 100px "Doto"'), fonts.ready]).catch(() => undefined)
      : Promise.resolve();
    const timeout = new Promise((r) => setTimeout(r, 1500));
    void Promise.race([loaded, timeout]).then(() => live && setFontsReady(true));
    return () => {
      live = false;
    };
  }, []);

  const root = useRef<HTMLElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const overlay = useRef<HTMLDivElement>(null);
  const veil = useRef<HTMLDivElement>(null);
  const docket = useRef<HTMLElement>(null);
  const tucked = useRef<HTMLDivElement>(null);
  const header = useRef<HTMLElement>(null);
  const words = useRef<HTMLDivElement>(null);
  /** Opened behind the welcome's mic as it flies past: everything is in its place already. */
  const [behindMic] = useState(() => useFlight.getState().phase === "flying");
  const controls = useRef<GlassControls>({
    zoom: 9,
    lift: 0.9,
    straighten: 0,
    level: 0,
    paused: behindMic,
  });
  const leaving = useRef(false);
  const [fit, setFit] = useState<Fit>({ zoom: 5, lift: 0.42, top: 95, px: 290 });
  const rest = useRef(fit);

  useLayoutEffect(() => {
    const measure = () => {
      const s = stage.current?.getBoundingClientRect();
      const head = header.current?.getBoundingClientRect();
      const text = words.current?.getBoundingClientRect();
      if (!s || !head || !text || s.height === 0) return;
      const next = fitMic(s.height, head.bottom - s.top + 10, text.top - s.top - 14);
      rest.current = next;
      setFit(next);
      if (reducedMotion() || window.scrollY < 4) {
        Object.assign(controls.current, { zoom: next.zoom, lift: next.lift });
      }
    };
    if (!fontsReady) return;
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [fontsReady]);
  const scene = useMemo(() => homeScene(), []);

  // The tab bar's own mic shows only once the docket has slid over most of the glass (the
  // stage is sticky, so it never leaves the viewport by itself).
  useEffect(() => {
    let frame = 0;
    const check = () => {
      frame = 0;
      setMicInView(window.scrollY < window.innerHeight * 0.35);
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(check);
    };
    check();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(frame);
      setMicInView(false);
    };
  }, [setMicInView]);

  useMotion(root, () => {
    if (!fontsReady) return;
    const c = controls.current;
    const r = rest.current;
    // At rest only the sheet's title shows; the rest would sit half under the tab bar.
    gsap.set(tucked.current, { opacity: 0 });
    const stopWaiting = behindMic ? comeForward() : undefined;
    if (!behindMic) {
      // The mic arrives from the back of the stage, then the words rise in and the docket
      // slides up. Only after that does scrolling take over the glass.
      gsap.fromTo(
        c,
        { zoom: 9, lift: 0.9 },
        { zoom: r.zoom, lift: r.lift, duration: 1.8, ease: "settle", onComplete: scrub },
      );
      const h1 = overlay.current?.querySelector("h1");
      if (h1) riseLetters(h1, 0.35);
      gsap.from("[data-lift]", { y: 18, autoAlpha: 0, stagger: 0.1, delay: 0.55 });
      gsap.from(docket.current, { y: 120, duration: 1.1, delay: 0.6 });
    }

    // Behind the welcome's mic: all of it is there from the first glimpse, a little further
    // back, and it comes the last of the way forward as the mic goes by.
    function comeForward() {
      const arrive = gsap
        .timeline({ paused: true, defaults: { duration: 1.1, ease: "settle" }, onComplete: scrub })
        .fromTo(c, { zoom: r.zoom * 1.35, lift: r.lift }, { zoom: r.zoom, lift: r.lift }, 0)
        .fromTo(
          overlay.current,
          { scale: 0.88, transformOrigin: "50% 45%" },
          { scale: 1, clearProps: "transform,transformOrigin" },
          0,
        )
        .fromTo(docket.current, { y: 70 }, { y: 0 }, 0);
      const go = () => {
        c.paused = false;
        arrive.play();
      };
      if (useFlight.getState().phase !== "flying") {
        go();
        return undefined;
      }
      useFlight.setState({ homeReady: true });
      return useFlight.subscribe((s) => {
        if (s.phase !== "flying") go();
      });
    }

    // Scrolling the docket up pulls the glass back and dims the stage (Apple-style depth).
    function scrub() {
      gsap
        .timeline({
          scrollTrigger: {
            trigger: docket.current,
            start: `top bottom-=${PEEK}`,
            end: "top top",
            scrub: true,
            onUpdate: (st) => {
              c.paused = st.progress > 0.995;
            },
          },
        })
        .fromTo(
          c,
          { zoom: r.zoom, lift: r.lift, straighten: 0 },
          { zoom: r.zoom * 1.9, lift: r.lift + 0.3, straighten: 0.6, ease: "none" },
          0,
        )
        .to(overlay.current, { y: -60, autoAlpha: 0, ease: "none" }, 0)
        .to(veil.current, { opacity: 0.7, ease: "none" }, 0)
        .fromTo(tucked.current, { opacity: 0 }, { opacity: 1, duration: 0.12, ease: "none" }, 0);
      ScrollTrigger.refresh();
    }

    // Everything in the docket lifts in as it arrives.
    ScrollTrigger.batch("[data-reveal]", {
      start: "top 92%",
      once: true,
      onEnter: (els) => gsap.from(els, { y: 28, autoAlpha: 0, stagger: 0.09 }),
    });
    for (const el of root.current?.querySelectorAll<HTMLElement>("[data-scramble]") ?? []) {
      gsap.to(el, {
        scrambleText: { text: el.dataset.scramble ?? "", chars: "0123456789", speed: 0.5 },
        duration: 1.4,
        scrollTrigger: { trigger: el, start: "top 90%", once: true },
      });
    }
    return stopWaiting;
  }, [fontsReady]);

  const record = () => {
    if (leaving.current) return;
    leaving.current = true;
    warmAudio(); // inside the tap: the next screen starts listening by itself
    // One hearing today: it is almost surely the one being spoken about.
    const search = {
      ...(next?.inDays === 0 && next.count === 1 && focus ? { case: focus.id } : {}),
      listen: true,
    };
    const go = () => void navigate({ to: "/capture", search });
    if (reducedMotion()) return go();
    // The portal: the camera flies into the mic head, then Capture pulls back out of it.
    const c = controls.current;
    c.paused = false;
    gsap
      .timeline({ onComplete: go })
      .to(c, { zoom: 0.45, lift: -0.2, straighten: 1, duration: 0.75, ease: "portal" }, 0)
      .to(overlay.current, { autoAlpha: 0, y: -24, duration: 0.4, ease: "settle" }, 0)
      .to(docket.current, { y: 160, autoAlpha: 0, duration: 0.5, ease: "portal" }, 0)
      .to("nav[aria-label='Main']", { y: 40, autoAlpha: 0, duration: 0.4, ease: "portal" }, 0)
      .to(veil.current, { opacity: 1, backgroundColor: "#0b0b0c", duration: 0.25 }, 0.5);
  };

  return (
    <main ref={root} className="relative mx-auto max-w-md">
      <div ref={stage} className="sticky top-0 h-svh overflow-hidden">
        <GlassMic
          className="absolute inset-0"
          paintScene={scene}
          sceneKey={`${fontsReady}`}
          controls={controls}
          roundness={0.2}
          fallback={
            <span
              aria-hidden="true"
              className="absolute left-1/2 flex -translate-x-1/2 items-center justify-center rounded-full bg-ember text-on-ember"
              style={{ top: fit.top + fit.px * 0.1, width: fit.px * 0.5, height: fit.px * 0.5 }}
            >
              <Mic className="size-1/3" strokeWidth={1.8} />
            </span>
          }
        />
        <div
          ref={veil}
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-ground opacity-0"
        />

        <div
          ref={overlay}
          className={cn(
            "pointer-events-none absolute inset-0 flex flex-col justify-between px-6 pt-[calc(env(safe-area-inset-top)+16px)]",
            !fontsReady && "invisible",
          )}
          style={{ paddingBottom: PEEK + 22 }}
        >
          <header
            ref={header}
            data-lift
            className="pointer-events-auto flex h-11 items-center justify-between"
          >
            <Logo />
            <Link
              to="/settings"
              aria-label="Settings"
              className="flex size-11 items-center justify-center rounded-full border border-pill-line bg-pill backdrop-blur-[18px] transition-transform duration-300 ease-spring active:scale-90"
            >
              <Settings aria-hidden="true" className="size-5" />
            </Link>
          </header>

          <div ref={words} className="flex flex-col">
            {/* Keyed: its letters are split for the rise-in, so a change swaps the whole line
                rather than patching text GSAP has already moved. */}
            <h1
              key={`${plain} ${serif}`}
              className="text-[38px] leading-[1.02] font-extralight tracking-[-0.04em]"
            >
              {plain}{" "}
              <em className="font-serif text-[42px] font-normal tracking-[-0.01em] whitespace-nowrap">
                {serif}
              </em>
            </h1>
            <div data-lift className="pointer-events-auto mt-3.5">
              <NextBoard c={focus} more={(next?.count ?? 1) - 1} />
            </div>
          </div>
        </div>

        <button
          type="button"
          onClick={record}
          aria-label="Record an update: tap the mic and speak"
          className="absolute left-1/2 -translate-x-1/2 rounded-full focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
          style={{ top: fit.top, height: fit.px * 0.72, width: fit.px * 0.62 }}
        />
      </div>

      <section
        ref={docket}
        aria-label="Your court board"
        className="relative z-10 min-h-svh rounded-t-[36px] border-t border-pill-line bg-surface px-6"
        style={{ marginTop: -PEEK }}
      >
        <button
          type="button"
          onClick={() => docket.current && scrollToTarget(docket.current)}
          className="flex w-full flex-col items-center pt-2.5 pb-2"
        >
          <span aria-hidden="true" className="h-1 w-10 rounded-full bg-ink-dim/50" />
          <span className="mt-3 flex w-full items-center justify-between">
            <span className="text-[22px] font-light tracking-[-0.02em]">your court board</span>
            <span className="flex items-center gap-1.5 text-[15px] font-medium text-ink-dim">
              {ahead === 0 ? "nothing listed" : plural(ahead, "hearing", "hearings")}
              <ChevronUp aria-hidden="true" className="size-4" />
            </span>
          </span>
        </button>

        <div ref={tucked}>
          {diary.savedAt && (
            <p role="status" className="mt-3 text-[15px] leading-[1.45] font-semibold text-caution">
              Offline. Showing your diary as it was at{" "}
              {format(new Date(diary.savedAt), "h:mm a, d MMMM")}.
            </p>
          )}

          <WaitingSlip items={waiting} online={online} />
          <DuesSlip diary={diary} />
          <InstallCard />

          <CourtBoard diary={diary} now={now} />

          {ahead > 0 && (
            <Link
              to="/briefing"
              aria-label={`Hear ${day.toLowerCase() === "tomorrow" ? "tomorrow" : day}'s hearings read aloud`}
              data-reveal
              className="mt-5 flex min-h-20 items-center justify-between gap-4 rounded-[28px] border border-pill-line bg-pill px-5 py-4 transition-transform duration-300 ease-spring active:scale-[0.98]"
            >
              <span className="text-[22px] leading-[1.15] font-light tracking-[-0.02em]">
                Hear {day.toLowerCase() === "tomorrow" ? "tomorrow" : day}'s hearings
              </span>
              <span aria-hidden="true" className="flex h-8 items-end gap-[3px]">
                {[0, 180, 360, 90, 270].map((delay) => (
                  <span
                    key={delay}
                    className="h-full w-[3px] animate-eq rounded-full bg-ember"
                    style={{ animationDelay: `${delay}ms` }}
                  />
                ))}
              </span>
            </Link>
          )}

          {open > 0 && (
            <Link
              to="/tasks"
              className="mt-2 flex min-h-12 items-center justify-between px-5 text-[15px] font-medium text-ink-dim"
            >
              {plural(open, "thing", "things")} to do across your cases
              <ArrowRight aria-hidden="true" className="size-4" />
            </Link>
          )}

          <WordmarkFooter />
        </div>
      </section>
    </main>
  );
}

export function TodayPage() {
  const { data } = useDiary();
  const waiting = useOutbox();
  const online = useOnline();
  const now = useNow();
  if (!data) return null;
  return <TodayView diary={data} now={now} waiting={waiting} online={online} />;
}
