import { type RefObject, useLayoutEffect } from "react";
import { gsap, reducedMotion } from "@/lib/gsap";
import { endHandoff, releaseHandoff, startHandoff, takeHandoff } from "@/lib/handoff";

/** Where the way through opens: over the head of Today's glass mic, so Today comes out of it. */
const THROUGH_Y = 0.22;

function place(el: HTMLElement, box: DOMRect) {
  Object.assign(el.style, {
    position: "absolute",
    left: `${box.left}px`,
    top: `${box.top}px`,
    width: `${box.width}px`,
    height: `${box.height}px`,
    margin: "0",
  });
}

/**
 * Leaving the welcome, the button becomes the door: on the tap it gives a little, then the
 * pill swells to fill the screen and burns from its own colour to ember while its words lift
 * away, and its dark arrow disc rides to the middle and turns. `go` changes the route once
 * the screen is covered; Today then opens through the disc (`useThroughDoor`).
 * Returns false when it can't run (reduced motion, or a door already opening): go at once.
 */
export function openDoor(button: HTMLElement, go: () => void): boolean {
  if (reducedMotion() || document.getElementById("handoff")?.dataset.door) return false;
  const w = window.innerWidth;
  const h = window.innerHeight;
  const box = button.getBoundingClientRect();
  const look = getComputedStyle(button);
  const ember =
    getComputedStyle(document.documentElement).getPropertyValue("--color-ember").trim() ||
    "#ff5b22";

  const layer = startHandoff();
  layer.dataset.door = "1";

  const pill = document.createElement("div");
  pill.dataset.pill = "";
  place(pill, box);
  Object.assign(pill.style, {
    borderRadius: `${box.height / 2}px`,
    backgroundColor: look.backgroundColor,
  });

  // The words, as a copy at the same place and in the same type.
  const words = document.createElement("span");
  const [labelEl, discEl] = button.children.length >= 2 ? [...button.children] : [null, null];
  words.textContent = (labelEl ?? button).textContent;
  place(words, labelEl?.getBoundingClientRect() ?? box);
  Object.assign(words.style, {
    display: "flex",
    alignItems: "center",
    justifyContent: labelEl ? "flex-start" : "center",
    width: "auto",
    color: look.color,
    fontFamily: look.fontFamily,
    fontSize: look.fontSize,
    fontWeight: look.fontWeight,
    whiteSpace: "nowrap",
  });

  // The arrow disc, if the button has one: it becomes the way through.
  const disc = discEl?.cloneNode(true) as HTMLElement | undefined;
  const discBox = discEl?.getBoundingClientRect();
  if (disc && discBox) {
    disc.dataset.disc = "";
    place(disc, discBox);
    disc.style.transition = "none";
  }
  layer.append(pill, words, ...(disc ? [disc] : []));

  const cx = w / 2;
  const cy = h * THROUGH_Y;
  const grow = 1.5;
  layer.dataset.x = String(cx);
  layer.dataset.y = String(cy);
  layer.dataset.r = String(discBox ? (discBox.width * grow) / 2 : 0);

  const tl = gsap
    .timeline()
    // It gives under the thumb.
    .to(layer.children, {
      scale: 0.96,
      duration: 0.1,
      yoyo: true,
      repeat: 1,
      ease: "power1.inOut",
    })
    .to(words, { y: -28, autoAlpha: 0, duration: 0.3, ease: "power2.in" }, 0.12)
    // The pill fills the screen and burns to ember.
    .to(
      pill,
      {
        left: 0,
        top: 0,
        width: w,
        height: h,
        borderRadius: 0,
        backgroundColor: ember,
        duration: 0.78,
        ease: "portal",
      },
      0.14,
    );
  if (disc && discBox) {
    tl.to(
      disc,
      {
        left: cx - discBox.width / 2,
        top: cy - discBox.height / 2,
        scale: grow,
        duration: 0.78,
        ease: "portal",
      },
      0.14,
    ).to(disc.querySelector("svg"), { rotate: 45, duration: 0.5, ease: "spring" }, 0.42);
  }
  tl.call(go, [], 0.95);
  return true;
}

/**
 * Today's half: a hole opens through the ember door from the disc, wider and wider until the
 * whole of Today shows through and the door is gone. The disc is dark like Today's stage, so
 * the swap from disc to hole can't be seen.
 */
export function useThroughDoor(screen: RefObject<HTMLElement | null>) {
  useLayoutEffect(() => {
    const el = screen.current;
    const layer = takeHandoff();
    if (!el || !layer?.dataset.door) return;
    const pill = layer.querySelector<HTMLElement>("[data-pill]");
    const disc = layer.querySelector<HTMLElement>("[data-disc]");
    if (!pill) {
      endHandoff(layer);
      return;
    }
    const cx = Number(layer.dataset.x);
    const cy = Number(layer.dataset.y);
    const r0 = Number(layer.dataset.r);
    const far = Math.hypot(
      Math.max(cx, window.innerWidth - cx),
      Math.max(cy, window.innerHeight - cy),
    );
    const hole = { r: r0 };
    const paint = () => {
      const mask = `radial-gradient(circle at ${cx}px ${cy}px, transparent ${hole.r}px, #000 ${hole.r + 0.5}px)`;
      pill.style.setProperty("-webkit-mask-image", mask);
      pill.style.setProperty("mask-image", mask);
    };
    const ctx = gsap.context(() => {
      gsap
        .timeline({ onComplete: () => endHandoff(layer, 0.01) })
        .to(disc?.querySelector("svg") ?? {}, { autoAlpha: 0, duration: 0.14 }, 0)
        .call(paint, [], 0.14)
        .set(disc ?? {}, { autoAlpha: 0 }, 0.14)
        .to(hole, { r: far + 2, duration: 1.05, ease: "portal", onUpdate: paint }, 0.14)
        .fromTo(
          "nav[aria-label='Main']",
          { y: 60, autoAlpha: 0 },
          { y: 0, autoAlpha: 1, duration: 0.8, ease: "settle", clearProps: "all" },
          0.75,
        );
    });
    return () => {
      ctx.revert();
      pill.style.removeProperty("-webkit-mask-image");
      pill.style.removeProperty("mask-image");
      releaseHandoff(el, layer);
    };
  }, [screen]);
}
