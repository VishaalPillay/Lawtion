import { useNavigate } from "@tanstack/react-router";
import { format } from "date-fns";
import { ChevronLeft } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { type GlassControls, GlassMic, prefersReducedMotion } from "@/components/glass/GlassMic";
import { Advocate } from "@/components/law/Advocate";
import { Scribble } from "@/components/law/Scribble";
import { Signature } from "@/components/law/Signature";
import { Stamp } from "@/components/law/Stamp";
import { Stopwatch } from "@/components/law/Stopwatch";
import { FrostedPill, PrimaryButton } from "@/components/ui/PillButton";
import { clamp01, easePortal, PORTAL_MS, smoothstep } from "@/lib/motion";
import { markOnboarded } from "./onboarding";
import { SwipeCue } from "./SwipeCue";
import { paintWelcomeScene, WORDMARK, WORDMARK_BASELINE } from "./welcomeScene";

/** Camera distance at rest, and Style 2's 8x push into the glass at the end of the scroll. */
const START_ZOOM = 5;
/** Lifts the mic so it stands over the top half of the wordmark. */
const START_LIFT = 0.26;
/** At the end of the portal the grille head (0.2 above the mic's origin) is dead centre. */
const PORTAL_LIFT = -0.2;

/** Fictional sample from the demo seed (fixtures/seed/demo.yaml). Never real client data. */
const SAMPLE = {
  said: "Ramesh versus Suresh, adjourned to eighteenth January for evidence. Client has to bring the rent receipts.",
  shortNo: "O.S. 412/2025",
  title: "Ramesh vs Suresh",
  outcome: "Adjourned",
  nextDate: new Date(2027, 0, 18),
  purpose: "evidence",
  clientTask: "Bring the rent receipts",
};

function scrollToY(y: number, onDone?: () => void) {
  if (prefersReducedMotion()) {
    window.scrollTo(0, y);
    onDone?.();
    return;
  }
  const from = window.scrollY;
  const t0 = performance.now();
  const step = (now: number) => {
    const k = clamp01((now - t0) / PORTAL_MS);
    window.scrollTo(0, from + (y - from) * easePortal(k));
    if (k < 1) requestAnimationFrame(step);
    else onDone?.();
  };
  requestAnimationFrame(step);
}

/**
 * First-open welcome, Style 2 Story format: a sticky stage with the glass mic standing over
 * the wordmark. Scrolling straightens the mic and flies the camera into it (the portal), and
 * you land inside on what LAWTION does. Tapping the button plays the same portal.
 */
export function Welcome({ onFinish }: { onFinish: () => void }) {
  const [still] = useState(prefersReducedMotion);
  const [entryDay] = useState(() => new Date());
  const controls = useRef<GlassControls>({
    zoom: START_ZOOM,
    lift: START_LIFT,
    straighten: 0,
    level: 0,
  });
  const trackRef = useRef<HTMLDivElement>(null);
  const copyRef = useRef<HTMLDivElement>(null);
  const veilRef = useRef<HTMLDivElement>(null);
  const insideRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    // Style 2: no scrubbing under reduced motion. The stage stays still and simply scrolls by.
    if (still) return;
    let raf = 0;
    const update = () => {
      raf = 0;
      const track = trackRef.current;
      if (!track) return;
      const p = clamp01(window.scrollY / Math.max(1, track.offsetHeight - window.innerHeight));
      const c = controls.current;
      c.zoom = START_ZOOM * 8 ** -p;
      c.lift = START_LIFT + (PORTAL_LIFT - START_LIFT) * smoothstep(0, 0.8, p);
      c.straighten = smoothstep(0, 0.4, p);
      const shown = 1 - smoothstep(0, 0.25, p);
      const copy = copyRef.current;
      if (copy) {
        copy.style.opacity = String(shown);
        copy.style.transform = `translateY(${(shown - 1) * 18}px)`;
        copy.inert = shown < 0.1;
      }
      if (veilRef.current) veilRef.current.style.opacity = String(smoothstep(0.72, 0.97, p));
    };
    const onScroll = () => {
      if (!raf) raf = requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [still]);

  const enterMic = () => {
    const track = trackRef.current;
    if (!track) return;
    scrollToY(track.offsetTop + track.offsetHeight, () =>
      insideRef.current?.focus({ preventScroll: true }),
    );
  };

  return (
    <div className="bg-ground">
      <div ref={trackRef} className={still ? "relative h-svh" : "relative h-[220svh]"}>
        <div className="sticky top-0 h-svh overflow-hidden">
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
            ref={copyRef}
            className="pointer-events-none absolute inset-0 flex flex-col justify-between px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+24px)]"
          >
            <header className="pointer-events-auto flex items-center justify-between">
              <span className="text-xl font-medium tracking-[-0.02em]">lawtion</span>
              <FrostedPill onClick={onFinish}>Skip intro</FrostedPill>
            </header>

            <div className="pointer-events-auto flex flex-col gap-5 animate-lift-in">
              <p className="text-[21px] leading-[1.45]">
                Your voice munshi for the district court. Speak after the hearing, check what it
                heard, send your client the update.
              </p>
              <SwipeCue onTap={enterMic} />
            </div>
          </div>

          <div
            ref={veilRef}
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 bg-portal opacity-0"
          />
        </div>
      </div>

      <section
        aria-labelledby="inside-title"
        className="flex min-h-svh flex-col bg-portal px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+28px)] text-on-portal"
      >
        <header className="flex items-center justify-between">
          <FrostedPill onClick={() => scrollToY(0)} className="border-line pl-3">
            <ChevronLeft aria-hidden="true" className="size-[18px]" />
            Back
          </FrostedPill>
          <span className="text-xl font-medium tracking-[-0.02em]">lawtion</span>
        </header>

        <section
          aria-label="Twenty seconds from the corridor to a signed diary entry"
          className="mt-3.5 flex items-center gap-4"
        >
          <Stopwatch className="h-[134px] w-[120px] shrink-0" />
          <span className="flex flex-col gap-1">
            <span className="font-dots text-[60px] leading-[0.85] font-black">0:20</span>
            <span className="text-[15px] leading-[1.4] font-medium text-ink-dim">
              From the corridor to a signed diary entry.
            </span>
            <Scribble tilt={-4} className="origin-left text-[20px]">
              before the next item is called
            </Scribble>
          </span>
        </section>

        <h2
          id="inside-title"
          ref={insideRef}
          tabIndex={-1}
          className="mt-[22px] text-[28px] leading-[1.1] font-display tracking-[-0.01em] outline-none"
        >
          You talk.
        </h2>
        <div className="mt-2.5 flex items-end gap-2.5">
          <Advocate />
          <p className="flex-1 rounded-[22px_22px_22px_6px] bg-ground px-4 py-3.5 text-[17px] leading-[1.45]">
            “{SAMPLE.said}”
          </p>
        </div>

        <h2 className="mt-[22px] text-[28px] leading-[1.1] font-display tracking-[-0.01em]">
          It writes the diary.
        </h2>
        <div className="relative mt-2.5 rounded-[20px] bg-manila py-1.5 pr-4 pl-[58px]">
          <span
            aria-hidden="true"
            className="absolute inset-y-0 left-[46px] w-[1.5px] bg-capsule opacity-60"
          />
          <span
            aria-hidden="true"
            className="absolute top-3.5 left-2.5 flex w-[30px] flex-col items-center font-dots"
          >
            <span className="text-[22px] leading-none font-black">{format(entryDay, "dd")}</span>
            <span className="text-[11px] font-semibold">
              {format(entryDay, "MMM").toUpperCase()}
            </span>
          </span>
          <ul>
            <li className="flex min-h-11 items-end border-b border-on-manila-dim/25 pt-3 pb-2 text-base font-semibold">
              {SAMPLE.shortNo} · {SAMPLE.title}
            </li>
            <li className="flex min-h-11 flex-wrap items-center gap-x-2 gap-y-0.5 border-b border-on-manila-dim/25 py-2 text-[15px]">
              <span>
                Next:{" "}
                <b className="font-semibold">{format(SAMPLE.nextDate, "EEEE, d MMMM yyyy")}</b> ·{" "}
                {SAMPLE.purpose}
              </span>
              <span className="shrink-0 rotate-4 rounded-full bg-caution/12 px-2 py-0.5 text-[12px] font-bold text-caution">
                YEAR?
              </span>
            </li>
            <li className="flex min-h-11 items-center text-[15px]">
              Client: {SAMPLE.clientTask.toLowerCase()}
            </li>
          </ul>
          <span className="absolute -top-4 right-3">
            <Stamp size="lg" className="bg-manila/60">
              {SAMPLE.outcome}
            </Stamp>
          </span>
        </div>
        <p className="sr-only">The year was assumed, so the diary asks you to check it.</p>

        <h2 className="mt-[22px] text-[28px] leading-[1.1] font-display tracking-[-0.01em]">
          You sign it.
        </h2>
        <p className="mt-2 text-[15px] leading-[1.45] font-medium text-ink-dim">
          Nothing is saved until you sign off. Nothing reaches the client until you tap share.
        </p>
        <Signature />

        <div className="mt-auto flex flex-col gap-2.5 pt-4">
          <PrimaryButton onClick={onFinish}>Open the demo diary</PrimaryButton>
          <p className="text-center text-[13px] font-medium text-ink-dim">
            Demo cases are fictional.
          </p>
        </div>
      </section>
    </div>
  );
}

export function WelcomePage() {
  const navigate = useNavigate();
  return (
    <Welcome
      onFinish={() => {
        // TODO(workstream C contract): call POST /api/session/demo here once it is in the
        // OpenAPI schema, so the demo diary opens on a seeded, sandboxed workspace.
        markOnboarded();
        void navigate({ to: "/" });
      }}
    />
  );
}
