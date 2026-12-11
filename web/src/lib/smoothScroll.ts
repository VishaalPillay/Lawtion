import Lenis from "lenis";
import { useEffect } from "react";
import { gsap, reducedMotion, ScrollTrigger } from "@/lib/gsap";

let lenis: Lenis | null = null;

/** Jump to the top without easing (route changes), whether or not Lenis is running. */
export function scrollToTop() {
  if (lenis) lenis.scrollTo(0, { immediate: true, force: true });
  else window.scrollTo(0, 0);
}

/** Smooth-scroll to a y position or element, falling back to the browser's own. */
export function scrollToTarget(target: number | HTMLElement, duration = 1.2, onDone?: () => void) {
  if (lenis) {
    lenis.scrollTo(target, {
      duration,
      easing: (t) => gsap.parseEase("portal")(t),
      onComplete: () => onDone?.(),
    });
    return;
  }
  const y = typeof target === "number" ? target : target.getBoundingClientRect().top + scrollY;
  window.scrollTo({ top: y, behavior: reducedMotion() ? "auto" : "smooth" });
  if (onDone) window.setTimeout(onDone, reducedMotion() ? 0 : duration * 1000);
}

/**
 * Lenis drives the page scroll on wheels and trackpads (the projector demo), weighted, never
 * floaty. Phones keep their native touch scroll. GSAP's ticker runs it, so ScrollTrigger and
 * Lenis share one clock. Off under reduced motion.
 */
export function useSmoothScroll() {
  useEffect(() => {
    if (reducedMotion()) return;
    const instance = new Lenis({ lerp: 0.1 });
    lenis = instance;
    instance.on("scroll", ScrollTrigger.update);
    const tick = (t: number) => instance.raf(t * 1000);
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);
    // Lenis measures the page once and can miss it growing when the diary arrives, which
    // leaves it thinking there is nothing to scroll. Measure again whenever the body changes
    // size and whenever ScrollTrigger re-measures.
    // Only the measurements: Lenis's own resize() also snaps the scroll to where it is, which
    // would cancel a scroll already under way.
    const measure = () => instance.dimensions.resize();
    const observer = new ResizeObserver(measure);
    observer.observe(document.body);
    ScrollTrigger.addEventListener("refresh", measure);
    return () => {
      observer.disconnect();
      ScrollTrigger.removeEventListener("refresh", measure);
      gsap.ticker.remove(tick);
      instance.destroy();
      lenis = null;
    };
  }, []);
}
