import { useNavigate } from "@tanstack/react-router";
import { ChevronLeft } from "lucide-react";
import { type MouseEvent, type ReactNode, useRef, useState } from "react";
import { type GlassControls, GlassMic, prefersReducedMotion } from "@/components/glass/GlassMic";
import { Advocate } from "@/components/law/Advocate";
import { Logo } from "@/components/law/BandsMark";
import { Dial } from "@/components/law/Dial";
import { Scribble } from "@/components/law/Scribble";
import { FrostedPill, PrimaryButton } from "@/components/ui/PillButton";
import { DateStamp, FileBoard, OutcomeStamp, PenLine, Printed, Tape } from "@/features/cases/paper";
import { gsap, type ScrollTrigger, useMotion } from "@/lib/gsap";
import { smoothstep } from "@/lib/motion";
import { scrollToTarget } from "@/lib/smoothScroll";
import { cn } from "@/lib/utils";
import { openDoor } from "./door";
import { markOnboarded } from "./onboarding";
import { SwipeCue } from "./SwipeCue";
import { paintWelcomeScene, WORDMARK, WORDMARK_BASELINE } from "./welcomeScene";

/** Camera distance at rest, and Style 2's 8x push into the glass. */
const START_ZOOM = 5;
/** Lifts the mic so it stands over the top half of the wordmark. */
const START_LIFT = 0.26;
/** At the end of the portal the grille head (0.2 above the mic's origin) is dead centre. */
const PORTAL_LIFT = -0.2;

/** Fictional sample from the demo seed (fixtures/seed/demo.yaml). Never real client data. */
const SAMPLE = {
  said: "Ramesh versus Suresh, adjourned to eighteenth January for evidence. Client has to bring the rent receipts.",
  court: "II Additional District Court, Chennai",
  shortNo: "O.S. 412/2025",
  petitioner: "Ramesh",
  respondent: "Suresh",
  outcome: "Adjourned",
  weekday: "Monday",
  day: "18 January",
  year: "2027",
  purpose: "evidence",
  clientTask: "bring the rent receipts",
};

/** The twenty seconds, split the way the story tells them: talk, it writes, you sign. */
const SPLITS = [8, 14, 20] as const;

/** The header's twenty small ticks, with a gap before each new part of the story. */
const MINIS = Array.from({ length: 20 }, (_, i) => ({
  id: `second-${i}`,
  gap: (SPLITS as readonly number[]).slice(0, -1).includes(i),
}));

const clock = (s: number) => `0:${String(Math.round(s)).padStart(2, "0")}`;

/** A heading with its one serif word. */
function Beat({ id, children }: { id?: string; children: ReactNode }) {
  return (
    <h2
      id={id}
      tabIndex={id ? -1 : undefined}
      data-in
      className="text-[46px] leading-[0.98] font-extralight tracking-[-0.045em] outline-none"
    >
      {children}
    </h2>
  );
}

const Serif = ({ children }: { children: ReactNode }) => (
  <em className="font-serif text-[1.08em] font-normal tracking-[-0.01em]">{children}</em>
);

/**
 * First-open welcome, Style 2 Story format, all on one pinned stage. The glass mic stands
 * over the wordmark; scrolling flies the camera into the mic head, and the inside is born
 * out of it in a widening circle: no blank screen between. Inside, four beats play on the
 * same stage as you keep scrolling: twenty seconds on a stopwatch, you talk (the words light
 * up), it writes the diary (a real file cover fills in and is stamped), you sign it. Then
 * the way into the demo diary rises from below. Under reduced motion it is a plain page.
 */
export function Welcome({ onFinish }: { onFinish: () => void }) {
  const [still] = useState(prefersReducedMotion);
  const [secs, setSecs] = useState(still ? 20 : 0);
  const controls = useRef<GlassControls>({
    zoom: START_ZOOM,
    lift: START_LIFT,
    straighten: 0,
    level: 0,
  });
  const root = useRef<HTMLDivElement>(null);
  const track = useRef<HTMLDivElement>(null);
  const story = useRef<ScrollTrigger | null>(null);

  useMotion(root, () => {
    const c = controls.current;
    const portal = { p: 0 };
    const count = { s: 0 };
    const sweep = { s: 0 };
    const counter = root.current?.querySelector<HTMLElement>("[data-count]");
    const minis = gsap.utils.toArray<HTMLElement>("[data-mini]");
    const beat = (name: string) => `[data-beat='${name}']`;

    const tl = gsap.timeline({
      defaults: { ease: "none" },
      scrollTrigger: {
        trigger: track.current,
        start: "top top",
        end: "bottom bottom",
        scrub: true,
      },
      // The glass is fully behind the inside from the end of the portal: stop drawing it.
      onUpdate: () => {
        c.paused = tl.time() > 2.05;
      },
    });
    story.current = tl.scrollTrigger ?? null;

    // The portal: 8x into the glass, the mic straightening, the hero copy lifting away.
    tl.to(
      portal,
      {
        p: 1,
        duration: 2,
        onUpdate: () => {
          const p = portal.p;
          c.zoom = START_ZOOM * 8 ** -p;
          c.lift = START_LIFT + (PORTAL_LIFT - START_LIFT) * smoothstep(0, 0.8, p);
          c.straighten = smoothstep(0, 0.4, p);
        },
      },
      0,
    )
      .to("[data-hero]", { autoAlpha: 0, y: -18, duration: 0.5 }, 0)
      // The inside is born out of the grille head, which the camera reaches dead centre.
      .fromTo(
        "[data-inside]",
        { clipPath: "circle(0% at 50% 50%)" },
        { clipPath: "circle(75% at 50% 50%)", duration: 0.85, ease: "power2.in" },
        1.15,
      )
      // A thin ember rim rides the edge of the opening, and burns off as it fills the screen.
      .fromTo(
        "[data-rim]",
        { width: 0, height: 0, autoAlpha: 1 },
        {
          width: () => 1.5 * Math.hypot(innerWidth, innerHeight) * Math.SQRT1_2,
          height: () => 1.5 * Math.hypot(innerWidth, innerHeight) * Math.SQRT1_2,
          duration: 0.85,
          ease: "power2.in",
        },
        1.15,
      )
      .to("[data-rim]", { autoAlpha: 0, duration: 0.25 }, 1.8)
      .addLabel("clock", 2.1);

    // Beat 1: twenty seconds on the stopwatch.
    tl.from(`${beat("clock")} [data-in]`, { autoAlpha: 0, y: 26, stagger: 0.1, duration: 0.4 }, 1.2)
      .to(
        count,
        {
          s: 20,
          duration: 1.2,
          onUpdate: () => setSecs(Math.round(count.s)),
        },
        2.1,
      )
      .to(beat("clock"), { autoAlpha: 0, y: -40, duration: 0.45 }, 3.7);

    // From here the header keeps time: twenty small ticks fill as the story goes.
    const keep = (from: number, to: number, at: number, duration: number) => {
      tl.to(
        sweep,
        {
          s: to,
          duration,
          onUpdate: () => {
            if (counter) counter.textContent = clock(sweep.s);
          },
        },
        at,
      ).to(
        minis.slice(from, to),
        { backgroundColor: "var(--color-ember)", stagger: duration / (to - from), duration: 0.01 },
        at,
      );
    };
    tl.fromTo("[data-keeper]", { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.3 }, 3.9);

    // Beat 2: you talk. The words light up one by one.
    tl.from(`${beat("talk")} [data-in]`, { autoAlpha: 0, y: 26, stagger: 0.1, duration: 0.4 }, 3.95)
      .fromTo("[data-word]", { opacity: 0.16 }, { opacity: 1, stagger: 0.065, duration: 0.12 }, 4.2)
      .to(beat("talk"), { autoAlpha: 0, y: -40, duration: 0.45 }, 5.8);
    keep(0, 8, 4.2, 1.4);

    // Beat 3: it writes the diary. The file slides in, the pen writes, tape, stamps.
    tl.from(`${beat("diary")} [data-in]`, { autoAlpha: 0, y: 26, duration: 0.4 }, 6.05)
      .fromTo(
        "[data-file]",
        { y: 120, rotate: 7, autoAlpha: 0 },
        { y: 0, rotate: -1.4, autoAlpha: 1, duration: 0.55, ease: "power2.out" },
        6.1,
      )
      .fromTo(
        "[data-write]",
        { clipPath: "inset(0 100% 0 0)" },
        { clipPath: "inset(0 0% 0 0)", stagger: 0.16, duration: 0.2 },
        6.45,
      )
      .fromTo(
        "[data-tape]",
        { scaleX: 0 },
        { scaleX: 1, transformOrigin: "left", duration: 0.2 },
        7.05,
      )
      .fromTo(
        "[data-datestamp]",
        { scale: 1.8, autoAlpha: 0 },
        { scale: 1, autoAlpha: 1, duration: 0.1, ease: "power4.in" },
        7.25,
      )
      .fromTo(
        "[data-year]",
        { scaleX: 0, transformOrigin: "left" },
        { scaleX: 1, duration: 0.12 },
        7.38,
      )
      .fromTo(
        "[data-query]",
        { autoAlpha: 0, rotate: -30 },
        { autoAlpha: 1, rotate: -8, duration: 0.1 },
        7.48,
      )
      .fromTo(
        "[data-stamp]",
        { scale: 2, autoAlpha: 0 },
        { scale: 1, autoAlpha: 1, duration: 0.1, ease: "power4.in" },
        7.58,
      )
      .to(beat("diary"), { autoAlpha: 0, y: -40, duration: 0.45 }, 7.95);
    keep(8, 14, 6.1, 1.6);

    // Beat 4: you sign it. The pen draws the signature, the seal comes down.
    const pen = root.current?.querySelector<SVGPathElement>("[data-sign] path");
    const length = pen?.getTotalLength?.() ?? 400;
    tl.from(`${beat("sign")} [data-in]`, { autoAlpha: 0, y: 26, stagger: 0.1, duration: 0.4 }, 8.2)
      .fromTo(
        "[data-sign] path",
        { strokeDasharray: length, strokeDashoffset: length },
        { strokeDashoffset: 0, duration: 0.7 },
        8.45,
      )
      .fromTo(
        "[data-seal]",
        { scale: 1.9, autoAlpha: 0 },
        { scale: 1, autoAlpha: 1, duration: 0.12, ease: "power4.in" },
        9.2,
      )
      .to({}, { duration: 0.8 }, 9.35);
    keep(14, 20, 8.45, 0.9);
  });

  const enter = () => {
    const into = () =>
      root.current?.querySelector<HTMLElement>("#inside-title")?.focus({ preventScroll: true });
    const at = story.current?.labelToScroll("clock");
    if (at !== undefined) scrollToTarget(at, 1.6, into);
    else {
      const inside = root.current?.querySelector<HTMLElement>("[data-inside]");
      if (inside) scrollToTarget(inside, 1.2, into);
    }
  };

  /** The button swells into the door to Today (door.ts); straight through without motion. */
  const finish = (e: MouseEvent<HTMLButtonElement>) => {
    if (!openDoor(e.currentTarget, onFinish)) onFinish();
  };

  // Each beat stands in the middle of the space it has: under the header, and above the way
  // in for the last one, which rises into the bottom of the screen.
  const beatClass = still
    ? "relative px-6 py-12"
    : "absolute inset-0 flex flex-col justify-center px-6 pt-[calc(env(safe-area-inset-top)+84px)] pb-[5svh]";

  return (
    <div ref={root} className="bg-ground">
      <div ref={track} className={still ? "relative" : "relative h-[820svh]"}>
        <div className={still ? "relative" : "sticky top-0 h-svh overflow-hidden"}>
          <div className="relative h-svh overflow-hidden">
            <GlassMic
              className="absolute inset-0"
              paintScene={paintWelcomeScene}
              controls={controls}
              fallback={
                <h1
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
              data-hero
              className="pointer-events-none absolute inset-0 flex flex-col justify-between px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+24px)]"
            >
              <header className="pointer-events-auto flex items-center justify-between">
                <Logo />
                <FrostedPill onClick={finish}>Skip intro</FrostedPill>
              </header>

              <div className="pointer-events-auto flex flex-col gap-5 animate-lift-in">
                <p className="text-[21px] leading-[1.45]">
                  Your voice munshi for the district court. Speak after the hearing, check what it
                  heard, send your client the update.
                </p>
                <SwipeCue onTap={enter} />
              </div>
            </div>
          </div>

          {!still && (
            <span
              data-rim
              aria-hidden="true"
              className="pointer-events-none invisible absolute top-1/2 left-1/2 z-20 size-0 -translate-x-1/2 -translate-y-1/2 rounded-full border-[1.5px] border-ember"
            />
          )}

          {/* The inside: one stage for every beat while animated, a plain page when still. */}
          <section
            data-inside
            aria-labelledby="inside-title"
            className={cn(
              "bg-portal text-on-portal",
              still ? "relative" : "absolute inset-0 overflow-hidden",
            )}
            style={still ? undefined : { clipPath: "circle(0% at 50% 50%)" }}
          >
            <header
              className={cn(
                "z-10 flex items-center justify-between gap-3 px-6 pt-[calc(env(safe-area-inset-top)+20px)]",
                still ? "relative" : "absolute inset-x-0 top-0",
              )}
            >
              <FrostedPill onClick={() => scrollToTarget(0)} className="pl-3">
                <ChevronLeft aria-hidden="true" className="size-[18px]" />
                Back
              </FrostedPill>
              {!still && (
                <span data-keeper aria-hidden="true" className="flex flex-col items-center gap-1.5">
                  <span
                    data-count
                    className="font-dots text-[17px] leading-none font-semibold text-led"
                  >
                    0:00
                  </span>
                  <span className="flex gap-[3px]">
                    {MINIS.map((m) => (
                      <span
                        key={m.id}
                        data-mini
                        className={cn("h-2.5 w-[2px] rounded-full bg-ink/25", m.gap && "ml-1.5")}
                      />
                    ))}
                  </span>
                </span>
              )}
              <Logo />
            </header>

            {/* Beat 1: twenty seconds. */}
            <div
              data-beat="clock"
              className={cn(beatClass, !still && "items-center justify-center pt-0 text-center")}
            >
              <div data-in className="relative mx-auto size-[min(76vw,46svh,330px)]">
                <Dial seconds={secs} className="absolute inset-0 size-full" />
                <span
                  aria-hidden="true"
                  className="absolute inset-0 flex items-center justify-center font-dots text-[clamp(64px,22vw,96px)] leading-none font-black tracking-[-0.04em] text-led"
                >
                  {clock(secs)}
                </span>
              </div>
              <h2
                id="inside-title"
                tabIndex={-1}
                data-in
                className="mt-8 text-[30px] leading-[1.12] font-extralight tracking-[-0.035em] outline-none"
              >
                From the corridor to a <Serif>signed</Serif> diary entry in twenty seconds.
              </h2>
              <span data-in className="mt-3 block">
                <Scribble tilt={-3} className="text-[22px]">
                  before the next item is called
                </Scribble>
              </span>
            </div>

            {/* Beat 2: you talk. */}
            <div data-beat="talk" className={beatClass}>
              <Beat>
                you <Serif>talk.</Serif>
              </Beat>
              <p data-in className="mt-7 text-[27px] leading-[1.32] font-light tracking-[-0.02em]">
                <span
                  aria-hidden="true"
                  className="mr-1 font-serif text-[1.3em] leading-none text-ember"
                >
                  “
                </span>
                {SAMPLE.said.split(" ").map((w, i) => (
                  // biome-ignore lint/suspicious/noArrayIndexKey: a fixed sentence; words repeat.
                  <span key={i} data-word>
                    {w}{" "}
                  </span>
                ))}
                <span
                  aria-hidden="true"
                  className="font-serif text-[1.3em] leading-none text-ember"
                >
                  ”
                </span>
              </p>
              <span data-in className="mt-8 flex items-center gap-3">
                <Advocate />
                <span aria-hidden="true" className="flex h-6 items-center gap-[3px]">
                  {[0.4, 0.75, 1, 0.6, 0.85, 0.45, 0.7, 0.35].map((h, i) => (
                    <span
                      // biome-ignore lint/suspicious/noArrayIndexKey: fixed decorative bars.
                      key={i}
                      className="w-[3px] rounded-full bg-ember animate-voice-bar"
                      style={{ height: `${h * 24}px`, animationDelay: `${i * 70}ms` }}
                    />
                  ))}
                </span>
                <span className="text-[15px] font-medium text-ink-dim">
                  You, in the corridor, in Tanglish.
                </span>
              </span>
            </div>

            {/* Beat 3: it writes the diary. */}
            <div data-beat="diary" className={beatClass}>
              <Beat>
                it writes the <Serif>diary.</Serif>
              </Beat>
              <div data-file className="mx-auto mt-9 w-full max-w-[330px]">
                <FileBoard id="welcome-sample" sheets={3} coverClassName="pt-4 pr-5 pb-5 pl-7">
                  <span className="flex flex-col gap-1 pr-24">
                    <Printed>In the court of</Printed>
                    <span
                      data-write
                      className="truncate font-pen text-[15px] leading-tight font-bold text-pen"
                    >
                      {SAMPLE.court}
                    </span>
                  </span>
                  <span data-stamp className="absolute top-4 right-3.5 z-[3]">
                    <OutcomeStamp tilt={-8}>{SAMPLE.outcome}</OutcomeStamp>
                  </span>
                  <span className="mt-3 flex items-baseline gap-2">
                    <Printed>No.</Printed>
                    <span
                      data-write
                      className="font-pen text-[28px] leading-none font-bold text-pen"
                    >
                      {SAMPLE.shortNo}
                    </span>
                  </span>
                  <span className="mt-3 flex flex-col">
                    <span data-write className="block">
                      <PenLine size="lg" label="Petitioner">
                        {SAMPLE.petitioner}
                      </PenLine>
                    </span>
                    <Printed className="my-1.5 self-center text-[9px]">— Versus —</Printed>
                    <span data-write className="block">
                      <PenLine size="lg" label="Respondent">
                        {SAMPLE.respondent}
                      </PenLine>
                    </span>
                  </span>
                  <span data-tape className="mt-6 block">
                    <Tape knotAt={0.82} />
                  </span>
                  <span className="mt-5 flex items-end justify-between gap-2">
                    <span data-datestamp aria-hidden="true">
                      <DateStamp
                        label="Next date"
                        weekday={SAMPLE.weekday}
                        date={
                          <>
                            {SAMPLE.day}{" "}
                            <span className="relative">
                              <span
                                data-year
                                className="absolute -inset-x-1 inset-y-0 -skew-x-6 bg-caution/70 mix-blend-multiply"
                              />
                              <span className="relative">{SAMPLE.year}</span>
                            </span>
                          </>
                        }
                      />
                    </span>
                    <span
                      data-query
                      className="mb-1 font-pen text-[17px] leading-none font-bold text-stamp-ink"
                    >
                      YEAR?
                    </span>
                  </span>
                  <span
                    data-write
                    className="mt-3 block font-pen text-[16px] leading-tight text-pen"
                  >
                    Client to {SAMPLE.clientTask} · for {SAMPLE.purpose}
                  </span>
                </FileBoard>
              </div>
              <p className="sr-only">
                Next date: <span>Monday, 18 January 2027</span>, for evidence. The year was assumed,
                so the diary asks you to check it.
              </p>
            </div>

            {/* Beat 4: you sign it. */}
            <div data-beat="sign" className={cn(beatClass, !still && "pb-[30svh]")}>
              <Beat>
                you <Serif>sign</Serif> it.
              </Beat>
              <p data-in className="mt-5 max-w-[320px] text-[19px] leading-[1.45] text-ink-dim">
                Nothing is saved until you sign off. Nothing reaches the client until you tap share.
              </p>
              <div data-in className="relative mt-8 h-[118px]">
                <svg
                  data-sign
                  aria-hidden="true"
                  viewBox="0 0 220 56"
                  fill="none"
                  className="absolute top-2 left-0 h-[64px] w-[250px]"
                >
                  <path
                    d="M6 40 C 18 6, 30 6, 30 30 S 44 52, 56 22 S 72 6, 78 34 C 82 48, 96 44, 104 26 S 122 10, 128 30 C 132 42, 150 44, 166 24 S 196 18, 214 30"
                    stroke="var(--color-ink)"
                    strokeWidth={2.2}
                    strokeLinecap="round"
                  />
                </svg>
                <span className="absolute top-[70px] right-[110px] left-0 h-px bg-ink/60" />
                <span className="absolute top-[78px] left-0 text-[13px] font-medium text-ink-dim">
                  Signed: you
                </span>
                <span
                  data-seal
                  aria-hidden="true"
                  className="ink absolute top-0 right-0 flex size-[92px] rotate-12 items-center justify-center rounded-full border-[3px] border-ember text-center text-[11px] leading-[1.3] font-bold tracking-[0.14em] text-ember"
                >
                  <span className="flex size-[78px] items-center justify-center rounded-full border border-ember">
                    CHECKED
                    <br />
                    BY YOU
                  </span>
                </span>
              </div>
            </div>
          </section>
        </div>
      </div>

      {/* The way in rises from below at the very end of the story (and ends the plain page). */}
      <div
        className={cn(
          "relative z-10 mx-auto flex max-w-md flex-col gap-2.5 px-6 pb-[calc(env(safe-area-inset-bottom)+28px)]",
          still ? "bg-portal pt-2" : "-mt-[30svh] h-[30svh] justify-end",
        )}
      >
        <PrimaryButton onClick={finish}>Open the demo diary</PrimaryButton>
        <p className="text-center text-[13px] font-medium text-ink-dim">
          Demo cases are fictional.
        </p>
      </div>
    </div>
  );
}

export function WelcomePage() {
  const navigate = useNavigate();
  return (
    <Welcome
      onFinish={() => {
        // The demo diary itself is created on the first call that needs it (lib/api/session).
        markOnboarded();
        void navigate({ to: "/" });
      }}
    />
  );
}
