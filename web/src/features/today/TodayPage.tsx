import { Link, useNavigate } from "@tanstack/react-router";
import { differenceInCalendarDays, format, parseISO, startOfDay } from "date-fns";
import { ChevronUp, Mic, Settings } from "lucide-react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { type GlassControls, GlassMic } from "@/components/glass/GlassMic";
import { Logo } from "@/components/law/BandsMark";
import { useStage } from "@/components/layout/stage";
import { WordmarkFooter } from "@/components/layout/WordmarkFooter";
import { briefingDayName } from "@/features/briefing/BriefingPage";
import {
  type Diary,
  type DiaryCase,
  type ScheduledCase,
  useDiary,
  useToggleTask,
} from "@/features/diary/diary";
import { useThroughDoor } from "@/features/onboarding/door";
import { InstallCard } from "@/features/settings/InstallApp";
import { gsap, reducedMotion, riseLetters, ScrollTrigger, useMotion } from "@/lib/gsap";
import type { OutboxItem } from "@/lib/offline/db";
import { useOnline } from "@/lib/offline/network";
import { useOutbox } from "@/lib/offline/outbox";
import { scrollToTarget } from "@/lib/smoothScroll";
import { cn } from "@/lib/utils";
import { DuesSlip } from "./DuesSlip";
import { homeScene } from "./homeScene";
import { NextBoard } from "./NextBoard";
import { TodoList } from "./TodoList";
import { WaitingSlip } from "./WaitingSlip";
import { WeekStrip } from "./WeekStrip";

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

const isScheduled = (c: DiaryCase): c is ScheduledCase => c.nextDate !== null;

/** The headline over the board: when the next hearing is, in plain words. */
function headline(todays: number, inDays: number | null): [string, string] {
  if (todays === 1) return ["your hearing is", "today."];
  if (todays > 1) return [`${todays} hearings`, "today."];
  if (inDays === null) return ["no hearings", "listed."];
  if (inDays === 1) return ["next hearing", "tomorrow."];
  return ["next hearing", `in ${inDays} days.`];
}

/**
 * Today, the home screen. The glass mic is the home (one screen, one mic): it stands on the
 * black stage, and under it the next hearing is set like the display board outside a court
 * hall (day, hall, item, then the case). Tapping the mic flies the camera into it on the way
 * to recording. The week, its hearings and the things to do are a sheet that peeks at the
 * bottom and slides up over the stage; as it does, the glass pulls back and dims.
 */
export function TodayView({
  diary,
  now,
  waiting = [],
  online = true,
  onToggleTask,
}: {
  diary: Diary;
  now: Date;
  /** Updates kept on this phone while offline, waiting to be checked. */
  waiting?: OutboxItem[];
  online?: boolean;
  /** Tick a task off, or back on (useToggleTask). */
  onToggleTask: (taskId: string) => void;
}) {
  const navigate = useNavigate();
  const setMicInView = useStage((s) => s.setMicInView);
  const day0 = startOfDay(now);
  const ahead = diary.cases
    .filter(isScheduled)
    .map((c) => ({ c, d: differenceInCalendarDays(parseISO(c.nextDate), day0) }))
    .filter(({ d }) => d >= 0)
    .sort(
      (a, b) =>
        a.d - b.d ||
        a.c.courtHall.localeCompare(b.c.courtHall) ||
        (a.c.item ?? 999) - (b.c.item ?? 999),
    );
  const today = ahead.filter(({ d }) => d === 0).map(({ c }) => c);
  const focus = ahead[0];
  const week = ahead.filter(({ d }) => d < 7).length;
  const open = diary.tasks.filter((t) => !t.done).length;
  const [plain, serif] = headline(today.length, focus?.d ?? null);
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
  const header = useRef<HTMLElement>(null);
  const words = useRef<HTMLDivElement>(null);
  const controls = useRef<GlassControls>({ zoom: 9, lift: 0.9, straighten: 0, level: 0 });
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

  // Opened from the welcome: Today shows through a hole that opens in the ember door the
  // welcome's button became, and the tab bar rises in after it.
  useThroughDoor(root);

  useMotion(root, () => {
    if (!fontsReady) return;
    const c = controls.current;
    const r = rest.current;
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
        .to(veil.current, { opacity: 0.7, ease: "none" }, 0);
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
  }, [fontsReady]);

  const record = () => {
    if (leaving.current) return;
    leaving.current = true;
    const search = today.length === 1 && today[0] ? { case: today[0].id } : {};
    const go = () => void navigate({ to: "/capture", search });
    if (reducedMotion()) return go();
    // The portal: the camera flies into the mic head, then Capture pulls back out of it.
    const c = controls.current;
    c.paused = false;
    gsap
      .timeline({ onComplete: go })
      .to(c, { zoom: 0.45, lift: -0.2, straighten: 1, duration: 1, ease: "portal" }, 0)
      .to(overlay.current, { autoAlpha: 0, y: -24, duration: 0.4, ease: "settle" }, 0)
      .to(docket.current, { y: 160, autoAlpha: 0, duration: 0.5, ease: "portal" }, 0)
      .to("nav[aria-label='Main']", { y: 40, autoAlpha: 0, duration: 0.4, ease: "portal" }, 0)
      .to(veil.current, { opacity: 1, backgroundColor: "#0b0b0c", duration: 0.3 }, 0.75);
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
              <NextBoard c={focus?.c} />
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
        aria-label="Your week"
        className="relative z-10 rounded-t-[36px] border-t border-pill-line bg-surface px-6"
        style={{ marginTop: -PEEK }}
      >
        <button
          type="button"
          onClick={() => docket.current && scrollToTarget(docket.current)}
          className="flex w-full flex-col items-center pt-2.5 pb-2"
        >
          <span aria-hidden="true" className="h-1 w-10 rounded-full bg-ink-dim/50" />
          <span className="mt-3 flex w-full items-center justify-between">
            <span className="text-[22px] font-light tracking-[-0.02em]">your week</span>
            <span className="flex items-center gap-1.5 text-[15px] font-medium text-ink-dim">
              {plural(week, "hearing", "hearings")} · {open} to do
              <ChevronUp aria-hidden="true" className="size-4" />
            </span>
          </span>
        </button>

        {diary.savedAt && (
          <p role="status" className="mt-3 text-[15px] leading-[1.45] font-semibold text-caution">
            Offline. Showing your diary as it was at{" "}
            {format(new Date(diary.savedAt), "h:mm a, d MMMM")}.
          </p>
        )}

        <WaitingSlip items={waiting} online={online} />
        <DuesSlip diary={diary} />
        <InstallCard />

        <WeekStrip cases={diary.cases} now={now} />

        <TodoList diary={diary} now={now} onToggle={onToggleTask} />

        <Link
          to="/briefing"
          aria-label={`Hear ${day.toLowerCase() === "tomorrow" ? "tomorrow" : day}'s hearings read aloud`}
          data-reveal
          className="mt-10 flex min-h-20 items-center justify-between gap-4 rounded-[28px] border border-pill-line bg-pill px-5 py-4 transition-transform duration-300 ease-spring active:scale-[0.98]"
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

        <WordmarkFooter />
      </section>
    </main>
  );
}

export function TodayPage() {
  const { data } = useDiary();
  const waiting = useOutbox();
  const online = useOnline();
  const toggleTask = useToggleTask();
  const [now] = useState(() => new Date());
  if (!data) return null;
  return (
    <TodayView diary={data} now={now} waiting={waiting} online={online} onToggleTask={toggleTask} />
  );
}
