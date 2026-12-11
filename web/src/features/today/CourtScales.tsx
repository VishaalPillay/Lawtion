import { Link } from "@tanstack/react-router";
import { ArrowRight } from "lucide-react";
import { useRef } from "react";
import { gsap, ScrollTrigger, useMotion } from "@/lib/gsap";

const PIVOT = { x: 171, y: 30 };
const ARM = 128;
const MAX_BALLS = 5;

const pad = (n: number) => String(n).padStart(2, "0");

/** Where each end of the beam sits at a tilt, so the pans hang straight under it. */
function ends(tilt: number) {
  const r = (tilt * Math.PI) / 180;
  return {
    left: { x: ARM * (1 - Math.cos(r)), y: -ARM * Math.sin(r) },
    right: { x: -ARM * (1 - Math.cos(r)), y: ARM * Math.sin(r) },
  };
}

function verdict(yours: number, theirs: number) {
  if (yours === 0 && theirs === 0) return "Clean slate. Nobody owes the court anything.";
  if (yours > theirs) return "The ball's in your court.";
  if (theirs > yours) return "The ball's in their court.";
  return "All square, for now.";
}

/**
 * Whose court is the ball in: the scales of justice, with one ball per open task. Yours (you
 * and your clients) on the left in ember, the other side's on the right. On the way in the
 * balls drop into the pans and the beam settles toward the heavier side.
 */
export function CourtScales({ yours, theirs }: { yours: number; theirs: number }) {
  const root = useRef<HTMLDivElement>(null);
  const tilt = -Math.max(-11, Math.min(11, (yours - theirs) * 3.5));
  const at = ends(tilt);

  useMotion(root, () => {
    const beam = root.current?.querySelector("[data-beam]");
    const left = root.current?.querySelector("[data-pan='left']");
    const right = root.current?.querySelector("[data-pan='right']");
    if (!beam || !left || !right) return;
    const state = { tilt: 0 };
    const apply = () => {
      const e = ends(state.tilt);
      beam.setAttribute("transform", `rotate(${state.tilt} ${PIVOT.x} ${PIVOT.y})`);
      left.setAttribute("transform", `translate(${e.left.x} ${e.left.y})`);
      right.setAttribute("transform", `translate(${e.right.x} ${e.right.y})`);
    };
    apply();
    const tl = gsap.timeline({ paused: true });
    tl.from("[data-ball]", {
      y: -90,
      autoAlpha: 0,
      duration: 0.7,
      ease: "bounce.out",
      stagger: 0.07,
    });
    tl.to(state, { tilt, duration: 1.6, ease: "elastic.out(1, 0.4)", onUpdate: apply }, "-=0.35");
    tl.from("[data-count]", { y: 18, autoAlpha: 0, stagger: 0.1 }, 0.2);
    ScrollTrigger.create({
      trigger: root.current,
      start: "top 85%",
      once: true,
      onEnter: () => tl.play(),
    });
  }, [yours, theirs]);

  const balls = (n: number, fill: string) => {
    const shown = Math.min(n, MAX_BALLS);
    return Array.from({ length: shown }, (_, i) => (
      <circle
        // biome-ignore lint/suspicious/noArrayIndexKey: identical balls, fixed order.
        key={i}
        data-ball
        cx={(i - (shown - 1) / 2) * 15}
        cy={-8.5}
        r={7}
        className={fill}
      />
    ));
  };

  return (
    <section aria-labelledby="court-title" className="mt-14">
      <div data-reveal className="flex items-baseline justify-between">
        <h2 id="court-title" className="text-[30px] leading-[1.1] font-light tracking-[-0.03em]">
          whose court?
        </h2>
        <Link
          to="/tasks"
          className="flex min-h-11 items-center gap-1 text-[15px] font-medium text-ink-dim"
        >
          All tasks
          <ArrowRight aria-hidden="true" className="size-4" />
        </Link>
      </div>
      <div ref={root}>
        <Link
          to="/tasks"
          aria-label={`${verdict(yours, theirs)} ${yours} open ${yours === 1 ? "task is" : "tasks are"} yours, ${theirs} the other side's.`}
          className="mt-2 block rounded-[28px] bg-raised px-4 pt-5 pb-5"
        >
          <svg aria-hidden="true" viewBox="0 0 342 150" className="block w-full overflow-visible">
            <line x1={171} y1={30} x2={171} y2={138} className="stroke-ink" strokeWidth={2} />
            <line
              x1={126}
              y1={138}
              x2={216}
              y2={138}
              className="stroke-ink"
              strokeWidth={2}
              strokeLinecap="round"
            />
            <g data-beam transform={`rotate(${tilt} ${PIVOT.x} ${PIVOT.y})`}>
              <line
                x1={PIVOT.x - ARM}
                y1={PIVOT.y}
                x2={PIVOT.x + ARM}
                y2={PIVOT.y}
                className="stroke-ink"
                strokeWidth={2.5}
                strokeLinecap="round"
              />
            </g>
            <circle cx={171} cy={30} r={5} className="fill-ink" />
            {(
              [
                ["left", PIVOT.x - ARM, at.left, yours, "fill-ember"],
                ["right", PIVOT.x + ARM, at.right, theirs, "fill-ink-dim"],
              ] as const
            ).map(([side, x, off, n, fill]) => (
              <g key={side} data-pan={side} transform={`translate(${off.x} ${off.y})`}>
                <path
                  d={`M${x} 30 L${x - 34} 84 M${x} 30 L${x + 34} 84`}
                  className="stroke-ink-dim"
                  strokeWidth={1.5}
                  fill="none"
                />
                <line
                  x1={x - 40}
                  y1={84}
                  x2={x + 40}
                  y2={84}
                  className="stroke-ink"
                  strokeWidth={3}
                  strokeLinecap="round"
                />
                <g transform={`translate(${x} 84)`}>{balls(n, fill)}</g>
              </g>
            ))}
          </svg>
          <p data-count className="mt-3 text-center text-[17px] font-medium">
            {verdict(yours, theirs)}
          </p>
          <div className="mt-3 flex items-end justify-between">
            <span data-count className="flex flex-col">
              <span className="font-dots text-[48px] leading-[0.9] font-black text-ember">
                {pad(yours)}
              </span>
              <span className="text-[15px] font-medium">yours</span>
            </span>
            <span data-count className="flex flex-col items-end">
              <span className="font-dots text-[48px] leading-[0.9] font-black text-ink-dim">
                {pad(theirs)}
              </span>
              <span className="text-[15px] font-medium text-ink-dim">theirs</span>
            </span>
          </div>
        </Link>
      </div>
    </section>
  );
}
