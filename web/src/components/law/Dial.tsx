import { type RefObject, useEffect, useRef } from "react";
import { gsap, reducedMotion } from "@/lib/gsap";
import { cn } from "@/lib/utils";

const TICKS = Array.from({ length: 60 }, (_, i) => {
  const a = (i / 60) * Math.PI * 2 - Math.PI / 2;
  return { i, cos: Math.cos(a), sin: Math.sin(a), major: i % 5 === 0 };
});
const OUTER = 96;

/**
 * A stopwatch bezel: sixty ticks round the glass mic. They fill in ember one per second of
 * talking, a small mark sits at twenty seconds (a whole update), and while the mic is live
 * every tick leans out with the voice, a ripple running round the dial. When the stopwatch
 * is started again (`rearm` changes), a short ember comet runs once round the bezel from
 * twelve o'clock, so a restart is seen and not only read. Decorative: the screen says in
 * words whether it is listening.
 */
export function Dial({
  seconds,
  level,
  target = 20,
  rearm = 0,
  className,
}: {
  /** Ticks filled so far, 0 to 60. */
  seconds: number;
  /** When given, the ticks follow this voice level (0..1) every frame. */
  level?: RefObject<number>;
  /** Where the small target mark sits, in seconds. */
  target?: number;
  /** Bump it to run the comet once round the dial: the stopwatch starting again. */
  rearm?: number;
  className?: string;
}) {
  const lines = useRef<(SVGLineElement | null)[]>([]);
  const comet = useRef<SVGCircleElement>(null);

  useEffect(() => {
    const el = comet.current;
    if (!rearm || !el || reducedMotion()) return;
    // pathLength 100: the dash is 16 long, and an offset of -100 carries it once round.
    const run = gsap
      .timeline()
      .set(el, { strokeDashoffset: 0, opacity: 0 })
      .to(el, { opacity: 1, duration: 0.12, ease: "none" }, 0)
      .to(el, { strokeDashoffset: -100, duration: 0.85, ease: "portal" }, 0)
      .to(el, { opacity: 0, duration: 0.3, ease: "none" }, 0.6);
    return () => {
      run.kill();
      gsap.set(el, { opacity: 0 });
    };
  }, [rearm]);

  useEffect(() => {
    if (!level) return;
    let raf = 0;
    let shown = 0;
    const t0 = performance.now();
    const frame = (now: number) => {
      const t = (now - t0) / 1000;
      // Ease towards the level so the dial breathes instead of flickering.
      shown += ((level.current ?? 0) - shown) * 0.25;
      for (const { i, cos, sin, major } of TICKS) {
        const line = lines.current[i];
        if (!line) continue;
        const ripple = 0.5 + 0.5 * Math.sin(t * 7 - i * 0.55);
        const reach = (major ? 10 : 6) + shown * 16 * ripple;
        line.setAttribute("x1", String(cos * (OUTER - reach)));
        line.setAttribute("y1", String(sin * (OUTER - reach)));
      }
      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf);
      for (const { i, cos, sin, major } of TICKS) {
        const reach = major ? 10 : 6;
        lines.current[i]?.setAttribute("x1", String(cos * (OUTER - reach)));
        lines.current[i]?.setAttribute("y1", String(sin * (OUTER - reach)));
      }
    };
  }, [level]);

  const mark = TICKS[target % 60];
  return (
    <svg
      aria-hidden="true"
      viewBox="-100 -100 200 200"
      className={cn("overflow-visible", className)}
    >
      {TICKS.map(({ i, cos, sin, major }) => {
        const reach = major ? 10 : 6;
        const on = i < seconds;
        return (
          <line
            key={i}
            ref={(el) => {
              lines.current[i] = el;
            }}
            data-tick={i}
            x1={cos * (OUTER - reach)}
            y1={sin * (OUTER - reach)}
            x2={cos * OUTER}
            y2={sin * OUTER}
            strokeLinecap="round"
            strokeWidth={major ? 1.6 : 1}
            className={cn(
              "transition-[stroke] duration-300",
              on ? "stroke-ember" : major ? "stroke-ink/45" : "stroke-ink/20",
            )}
          />
        );
      })}
      <circle
        ref={comet}
        r={OUTER - 5}
        pathLength={100}
        strokeDasharray="16 84"
        strokeLinecap="round"
        strokeWidth={3}
        transform="rotate(-90)"
        opacity={0}
        className="fill-none stroke-ember drop-shadow-[0_0_6px_var(--color-ember)]"
      />
      {mark && (
        <circle
          cx={mark.cos * (OUTER + 5.5)}
          cy={mark.sin * (OUTER + 5.5)}
          r={1.8}
          className="fill-ember"
        />
      )}
    </svg>
  );
}
