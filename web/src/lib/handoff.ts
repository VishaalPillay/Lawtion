import { gsap } from "@/lib/gsap";

/**
 * A layer drawn straight on <body>, so one animation can carry across a route change: the
 * screen being left builds its half on it (a file opening, a button swelling to fill the
 * screen), then the screen arriving plays the other half and clears it. Nothing in it is
 * interactive or read out. If no screen takes it (a navigation that never lands), it fades
 * away by itself, so it can never be left covering the app.
 */
const ID = "handoff";
const ABANDONED_MS = 4000;

export function startHandoff(): HTMLDivElement {
  document.getElementById(ID)?.remove();
  const layer = document.createElement("div");
  layer.id = ID;
  layer.setAttribute("aria-hidden", "true");
  Object.assign(layer.style, {
    position: "fixed",
    inset: "0",
    zIndex: "90",
    pointerEvents: "none",
    overflow: "hidden",
  });
  document.body.append(layer);
  window.setTimeout(() => {
    if (layer.isConnected && !layer.dataset.taken) endHandoff(layer);
  }, ABANDONED_MS);
  return layer;
}

/** The layer the last screen left, claimed by the screen arriving (or null if none). */
export function takeHandoff(): HTMLDivElement | null {
  const layer = document.getElementById(ID);
  if (!(layer instanceof HTMLDivElement)) return null;
  layer.dataset.taken = "1";
  return layer;
}

/** Fade the layer out and remove it. */
export function endHandoff(layer: HTMLElement | null, duration = 0.3) {
  if (!layer?.isConnected) return;
  gsap.killTweensOf(layer);
  gsap.to(layer, { autoAlpha: 0, duration, ease: "none", onComplete: () => layer.remove() });
}

/**
 * For the arriving screen's effect cleanup. React runs effects twice in development, so
 * the layer is cleared only once the screen's element has really left the page (a quick
 * Back mid-animation), never between the two runs.
 */
export function releaseHandoff(screen: HTMLElement, layer: HTMLElement) {
  window.setTimeout(() => {
    if (!screen.isConnected) endHandoff(layer, 0.15);
  }, 0);
}
