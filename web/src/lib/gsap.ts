import { gsap } from "gsap";
import { CustomEase } from "gsap/CustomEase";
import { ScrambleTextPlugin } from "gsap/ScrambleTextPlugin";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SplitText } from "gsap/SplitText";
import { type DependencyList, type RefObject, useLayoutEffect } from "react";

/**
 * GSAP for LAWTION, wired once (Style 2: Lenis for scroll, GSAP for everything that moves).
 * The three curves are registered under their Style 2 names so code matches the CSS tokens:
 * `settle` for entrances, `spring` for indicators and presses, `portal` for portals.
 */
gsap.registerPlugin(ScrollTrigger, CustomEase, SplitText, ScrambleTextPlugin);
CustomEase.create("settle", ".2,.8,.2,1");
CustomEase.create("spring", ".3,1.35,.4,1");
CustomEase.create("portal", ".75,0,.15,1");
gsap.defaults({ ease: "settle", duration: 0.8 });

export { gsap, ScrollTrigger, SplitText };

export function reducedMotion() {
  return (
    typeof window === "undefined" ||
    typeof window.matchMedia !== "function" ||
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

/**
 * Runs `setup` in a GSAP context scoped to `scope`, and reverts every tween and trigger it
 * made when the component leaves or `deps` change. Under reduced motion nothing runs, so the
 * page simply shows its final state (Style 2: honour reduced motion).
 */
export function useMotion(
  scope: RefObject<HTMLElement | null>,
  setup: () => void,
  deps: DependencyList = [],
) {
  useLayoutEffect(
    () => {
      if (reducedMotion() || !scope.current) return;
      const ctx = gsap.context(setup, scope.current);
      return () => ctx.revert();
    },
    // biome-ignore lint/correctness/useExhaustiveDependencies: the caller names the deps.
    deps,
  );
}

/**
 * Plays `motion` (made paused) once half of `el` is on screen, so something further down a
 * page doesn't play unseen. Return it from a `useMotion` setup: it stops watching on the way out.
 */
export function playWhenSeen(el: Element | null, motion: gsap.core.Animation) {
  if (!el) return undefined;
  const seen = new IntersectionObserver(
    ([entry]) => {
      if (!entry?.isIntersecting) return;
      motion.play();
      seen.disconnect();
    },
    { threshold: 0.5 },
  );
  seen.observe(el);
  return () => seen.disconnect();
}

/** Headline entrance: letters rise out of their own line, staggered (Style 2 Story/headline). */
export function riseLetters(target: Element | string, delay = 0) {
  const split = SplitText.create(target, { type: "lines,chars", mask: "lines" });
  gsap.from(split.chars, {
    yPercent: 110,
    duration: 1,
    ease: "settle",
    stagger: 0.025,
    delay,
  });
  return split;
}
