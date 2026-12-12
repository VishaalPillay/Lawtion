import { type RefObject, useLayoutEffect } from "react";
import { gsap, reducedMotion } from "@/lib/gsap";
import { endHandoff, releaseHandoff, startHandoff, takeHandoff } from "@/lib/handoff";

/** A buzz on Android at each hit; iOS has no vibration API and stays silent. */
function buzz(pattern: number | number[]) {
  try {
    navigator.vibrate?.(pattern);
  } catch {
    // Outside a gesture some browsers throw: a missed buzz is fine.
  }
}

/** A ring of ember that bursts out from a point and fades, on the hand-off layer. */
function shockwave(layer: HTMLElement, x: number, y: number, at: number, tl: gsap.core.Timeline) {
  const ring = document.createElement("div");
  Object.assign(ring.style, {
    position: "absolute",
    left: `${x - 40}px`,
    top: `${y - 40}px`,
    width: "80px",
    height: "80px",
    borderRadius: "999px",
    border: "3px solid var(--color-ember)",
    opacity: "0",
  });
  layer.append(ring);
  tl.fromTo(
    ring,
    { scale: 0.2, autoAlpha: 1 },
    { scale: 6, autoAlpha: 0, duration: 0.75, ease: "power2.out" },
    at,
  );
}

const SPARK_COLOURS = ["var(--color-ember)", "var(--color-led)", "var(--color-sheet)"];

/** Flecks of paper and ember thrown out from the stamp as it lands. */
function sparks(layer: HTMLElement, x: number, y: number, at: number, tl: gsap.core.Timeline) {
  for (let i = 0; i < 18; i++) {
    const s = document.createElement("div");
    const w = 5 + Math.random() * 7;
    Object.assign(s.style, {
      position: "absolute",
      left: `${x}px`,
      top: `${y}px`,
      width: `${w}px`,
      height: `${w * 0.45}px`,
      borderRadius: "1px",
      background: SPARK_COLOURS[i % SPARK_COLOURS.length],
      opacity: "0",
    });
    layer.append(s);
    const angle = (i / 18) * Math.PI * 2 + Math.random() * 0.4;
    const far = 90 + Math.random() * 130;
    tl.fromTo(
      s,
      { x: 0, y: 0, rotate: 0, autoAlpha: 1 },
      {
        x: Math.cos(angle) * far,
        y: Math.sin(angle) * far + 30,
        rotate: (Math.random() - 0.5) * 720,
        autoAlpha: 0,
        duration: 0.8 + Math.random() * 0.3,
        ease: "power3.out",
      },
      at,
    );
  }
}

export interface Filing {
  /** The new-case screen: it shakes on each hit. */
  page: HTMLElement;
  /** The saving call; resolves with the new case's id. */
  saved: Promise<string>;
  /** Change the route to the Cases page, the file in mid-air. */
  go: (caseId: string) => void;
  /** The save failed: everything is put back and the lawyer told. */
  fail: (error: unknown) => void;
}

/**
 * Filing a new case, the card's half. The two party tiles wind up and slam together, crushing
 * the "v."; the card folds up into a buff court bundle; the ember tape whips round it and
 * knots; FILED thumps on (only once the server has saved it) with a shockwave and flying
 * flecks; then the bundle crouches and is thrown up and off as the route changes. The Cases
 * page catches it (`useFiledLanding`). Reduced motion: no show, just the save and the route.
 */
export function fileIt({ page, saved, go, fail }: Filing) {
  if (reducedMotion()) {
    saved.then(go, fail);
    return;
  }
  const tiles = page.querySelectorAll<HTMLElement>("[data-tile]");
  const vs = page.querySelector<HTMLElement>("[data-vs]");
  const source = page.querySelector<HTMLElement>("[data-bundle-src]");
  const parties = page.querySelector<HTMLElement>("[data-parties]");
  const [left, right] = [tiles[0], tiles[1]];
  if (!left || !right || !source || !parties) {
    saved.then(go, fail);
    return;
  }

  const layer = startHandoff();
  layer.dataset.filed = "1";
  // Held by the filing itself until it is thrown: a slow save must not let the layer's
  // abandon timer clear the bundle mid-air. Released (with its own fallback) at the throw.
  layer.dataset.taken = "1";
  const throwIt = (caseId: string) => {
    delete layer.dataset.taken;
    window.setTimeout(() => {
      if (layer.isConnected && !layer.dataset.taken) endHandoff(layer);
    }, 4000);
    go(caseId);
  };
  layer.style.perspective = "1100px";

  // The dark that falls over the card while the bundle is made.
  const veil = document.createElement("div");
  Object.assign(veil.style, {
    position: "absolute",
    inset: "0",
    background: "var(--color-ground)",
    opacity: "0",
  });
  layer.append(veil);

  // The bundle, copied out of the page so it can outlive it.
  const meet = parties.getBoundingClientRect();
  const width = source.offsetWidth;
  const height = source.offsetHeight;
  const bundle = source.cloneNode(true) as HTMLElement;
  bundle.removeAttribute("data-bundle-src");
  bundle.dataset.bundle = "1";
  const startTop = meet.top + meet.height / 2 - height / 2;
  Object.assign(bundle.style, {
    position: "absolute",
    left: `${(window.innerWidth - width) / 2}px`,
    top: `${startTop}px`,
    width: `${width}px`,
    visibility: "visible",
    opacity: "0",
  });
  layer.append(bundle);
  const stamp = bundle.querySelector<HTMLElement>("[data-filed]");
  const centreY = (window.innerHeight - height) / 2 - 24;

  let id: string | null = null;
  let waiting = false;
  let failed = false;
  const slide = (right.getBoundingClientRect().left - left.getBoundingClientRect().left) / 2;

  const tl = gsap.timeline();
  tl
    // Wind up: the tiles pull apart, the "v." swells.
    .to(left, { x: -14, rotate: -2, duration: 0.16, ease: "power2.out" }, 0)
    .to(right, { x: 14, rotate: 2, duration: 0.16, ease: "power2.out" }, 0)
    .to(vs, { scale: 1.35, duration: 0.16, ease: "power2.out" }, 0)
    // Slam: they rush into each other and crush the "v.".
    .to(left, { x: slide, rotate: 0, duration: 0.2, ease: "power4.in" }, 0.16)
    .to(right, { x: -slide, rotate: 0, duration: 0.2, ease: "power4.in" }, 0.16)
    .to(vs, { scale: 0, rotate: 300, duration: 0.2, ease: "power4.in" }, 0.16)
    .call(() => buzz(22), [], 0.36)
    .to([left, right], { scaleX: 0.84, scaleY: 1.08, duration: 0.07, yoyo: true, repeat: 1 }, 0.36)
    .to(page, { keyframes: { x: [0, -9, 8, -6, 4, -2, 0] }, duration: 0.32, ease: "none" }, 0.36);
  shockwave(layer, window.innerWidth / 2, meet.top + meet.height / 2, 0.36, tl);
  tl
    // Fold: the card goes dark and the bundle folds up out of the crash.
    .to(veil, { autoAlpha: 0.88, duration: 0.45, ease: "power1.out" }, 0.48)
    .to([left, right], { scale: 0.5, autoAlpha: 0, duration: 0.3, ease: "power2.in" }, 0.48)
    .fromTo(
      bundle,
      { autoAlpha: 0, rotateX: -95, scale: 0.6, transformOrigin: "50% 100%" },
      { autoAlpha: 1, rotateX: 0, scale: 1, duration: 0.6, ease: "spring" },
      0.5,
    )
    .to(bundle, { y: centreY - startTop, duration: 0.55, ease: "settle" }, 0.62)
    // Tie: the tape whips across the cover, then the knot springs tight.
    .fromTo(
      bundle.querySelector("[data-tape]"),
      { scaleX: 0, transformOrigin: "0% 50%" },
      { scaleX: 1, duration: 0.3, ease: "power3.out" },
      1.08,
    )
    .fromTo(
      bundle.querySelector("[data-knot]"),
      { scale: 0, rotate: -70, transformOrigin: "50% 40%" },
      { scale: 1, rotate: 0, duration: 0.5, ease: "spring" },
      1.32,
    )
    .call(() => buzz(10), [], 1.38)
    // The stamp waits for the server: nothing is stamped FILED that wasn't saved.
    .call(
      () => {
        if (id === null && !failed) {
          waiting = true;
          tl.pause();
        }
      },
      [],
      1.84,
    )
    // Stamp: FILED falls from above the cover and thumps on.
    .fromTo(
      stamp,
      { scale: 2.8, rotate: -30, autoAlpha: 0 },
      { scale: 1, rotate: 0, autoAlpha: 1, duration: 0.24, ease: "power4.in" },
      1.86,
    )
    .call(() => buzz([30, 40, 18]), [], 2.1)
    .to(bundle, { y: `+=6`, duration: 0.06, yoyo: true, repeat: 1, ease: "none" }, 2.1)
    .to(layer, { keyframes: { x: [0, -12, 10, -7, 5, -2, 0] }, duration: 0.36, ease: "none" }, 2.1)
    .to(page, { keyframes: { x: [0, -6, 5, -3, 0] }, duration: 0.3, ease: "none" }, 2.1);
  if (stamp) {
    const box = { x: window.innerWidth / 2 + width * 0.22, y: centreY + height * 0.36 };
    shockwave(layer, box.x, box.y, 2.1, tl);
    sparks(layer, box.x, box.y, 2.1, tl);
  }
  tl
    // Throw: it crouches, then is flung up and off as the Cases page comes in.
    .to(bundle, { scaleY: 0.9, scaleX: 1.05, y: "+=16", duration: 0.18, ease: "power2.out" }, 2.62)
    .to(bundle, { y: "-=150", scale: 0.66, rotate: -12, duration: 0.32, ease: "power2.out" }, 2.8)
    .to(veil, { autoAlpha: 0, duration: 0.35, ease: "power1.in" }, 2.8)
    .call(() => id && throwIt(id), [], 3.12);

  saved.then(
    (caseId) => {
      id = caseId;
      if (waiting) tl.resume();
    },
    (error) => {
      failed = true;
      tl.kill();
      // Put the card back the way it was and say what happened.
      gsap.to([left, right, vs], {
        x: 0,
        rotate: 0,
        scale: 1,
        scaleX: 1,
        scaleY: 1,
        autoAlpha: 1,
        duration: 0.5,
        ease: "spring",
        clearProps: "transform,opacity,visibility",
      });
      gsap.set(page, { clearProps: "transform" });
      endHandoff(layer, 0.25);
      fail(error);
    },
  );
}

/**
 * The Cases page's half: the bundle thrown from the new-case card comes down in an arc,
 * spinning and shrinking into the folder in the tab bar, which gulps it and bounces; then the
 * new file drops onto the top of the shelf and its ember ring fades. Does nothing unless a
 * filing handed over (any other arrival on Cases).
 */
export function useFiledLanding(
  page: RefObject<HTMLElement | null>,
  slot: RefObject<HTMLElement | null>,
) {
  useLayoutEffect(() => {
    const layer = takeHandoff();
    if (!layer?.dataset.filed) return;
    const bundle = layer.querySelector<HTMLElement>("[data-bundle]");
    const folder = document.querySelector<HTMLElement>(
      'nav[aria-label="Main"] a[aria-label="Cases"]',
    );
    const icon = folder?.querySelector<SVGElement>("svg");
    const card = slot.current;
    const glow = card?.querySelector<HTMLElement>("[data-glow]");

    const tl = gsap.timeline({ onComplete: () => endHandoff(layer, 0.01) });
    if (card) gsap.set(card, { autoAlpha: 0 });
    if (bundle && folder) {
      const from = bundle.getBoundingClientRect();
      const to = folder.getBoundingClientRect();
      const dx = to.left + to.width / 2 - (from.left + from.width / 2);
      const dy = to.top + to.height / 2 - (from.top + from.height / 2);
      tl.to(bundle, { x: `+=${dx}`, duration: 0.66, ease: "power1.inOut" }, 0)
        .to(bundle, { y: `+=${dy}`, duration: 0.66, ease: "power2.in" }, 0)
        .to(bundle, { scale: 0.05, rotate: "+=340", duration: 0.66, ease: "power2.in" }, 0)
        .to(bundle, { autoAlpha: 0, duration: 0.08 }, 0.6)
        .call(() => buzz(16), [], 0.66);
      if (icon) {
        tl.to(
          icon,
          { scale: 1.7, color: "var(--color-ember)", duration: 0.12, ease: "power2.out" },
          0.62,
        )
          .to(icon, { scale: 1, duration: 0.7, ease: "elastic.out(1, 0.32)" }, 0.74)
          .set(icon, { clearProps: "color,transform" }, 1.5);
      }
      shockwave(layer, to.left + to.width / 2, to.top + to.height / 2, 0.66, tl);
    }
    if (card) {
      tl.fromTo(
        card,
        { y: -240, rotate: -8, scale: 1.08, autoAlpha: 0 },
        { y: 0, rotate: 0, scale: 1, autoAlpha: 1, duration: 0.8, ease: "spring" },
        bundle ? 0.9 : 0,
      ).call(() => buzz(12), [], bundle ? 1.25 : 0.35);
      if (glow) {
        tl.fromTo(
          glow,
          { autoAlpha: 1, scale: 0.97 },
          { autoAlpha: 0, scale: 1.06, duration: 1.6, ease: "power1.out" },
          bundle ? 1.3 : 0.4,
        );
      }
    }
    const screen = page.current;
    return () => {
      tl.kill();
      if (card) gsap.set(card, { clearProps: "all" });
      if (icon) gsap.set(icon, { clearProps: "color,transform" });
      if (screen) releaseHandoff(screen, layer);
      else endHandoff(layer, 0.01);
    };
  }, [page, slot]);
}
