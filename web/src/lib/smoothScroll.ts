import Lenis from "lenis";
import { useEffect } from "react";
import { gsap, reducedMotion, ScrollTrigger } from "@/lib/gsap";

let lenis: Lenis | null = null;

/** Jump to the top without easing (route changes), whether or not Lenis is running. */
export function scrollToTop() {
  if (lenis) lenis.scrollTo(0, { immediate: true, force: true });
  else window.scrollTo(0, 0);
}

/** A trackpad glide has ended once no wheel event comes for this long (or after the longest). */
const QUIET_MS = 120;
const LONGEST_GLIDE_MS = 2500;

/**
 * Keeps the page still while a screen change that was itself a scroll or swipe plays, and
 * returns the release. A trackpad goes on gliding after the fingers lift, so after the release
 * the rest of that same glide is still swallowed: the next screen opens at its top, and only a
 * fresh scroll moves it. `byWheel`: a wheel event is what started it, so a glide is on.
 */
export function holdScroll(byWheel = false): () => void {
  let releasedAt = 0;
  let lastWheel = byWheel ? performance.now() : Number.NEGATIVE_INFINITY;
  const off = new AbortController();
  const swallow = (e: Event) => {
    // Captured on the window, ahead of Lenis and the browser's own scrolling.
    if (e.cancelable) e.preventDefault();
    e.stopImmediatePropagation();
  };
  const onWheel = (e: Event) => {
    const now = performance.now();
    const spent =
      releasedAt > 0 && (now - lastWheel > QUIET_MS || now - releasedAt > LONGEST_GLIDE_MS);
    lastWheel = now;
    if (spent) off.abort();
    else swallow(e);
  };
  const options = { capture: true, passive: false, signal: off.signal };
  window.addEventListener("wheel", onWheel, options);
  const onTouch = (e: Event) => {
    if (!releasedAt) swallow(e);
  };
  window.addEventListener("touchmove", onTouch, options);
  return () => {
    if (releasedAt) return;
    releasedAt = performance.now();
    window.removeEventListener("touchmove", onTouch, options);
  };
}

/** Smooth-scroll to a y position or element, falling back to the browser's own. */
export function scrollToTarget(target: number | HTMLElement, duration = 1.2) {
  if (lenis) {
    lenis.scrollTo(target, {
      duration,
      easing: (t) => gsap.parseEase("portal")(t),
    });
    return;
  }
  const y = typeof target === "number" ? target : target.getBoundingClientRect().top + scrollY;
  window.scrollTo({ top: y, behavior: reducedMotion() ? "auto" : "smooth" });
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
