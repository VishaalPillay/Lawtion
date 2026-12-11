import { type RefObject, useLayoutEffect } from "react";
import { gsap, reducedMotion } from "@/lib/gsap";
import { endHandoff, releaseHandoff, startHandoff, takeHandoff } from "@/lib/handoff";

/** A ruled order sheet: faint blue-grey lines and the red margin rule of legal paper. */
const RULED =
  "linear-gradient(90deg, transparent 34px, rgb(194 58 18 / .4) 34px 35px, transparent 35px), " +
  "repeating-linear-gradient(180deg, transparent 0 25px, rgb(51 39 26 / .13) 25px 26px)";

/**
 * Opening a file from the deck or the register, the way a bundle is opened on a desk: it
 * lifts, the knot pops and the tape slips off, and the cover swings open on its spine onto
 * the ruled order sheet inside. A copy of the file plays this on the hand-off layer (so the
 * deck's 3D turn and the scroll box can't clip it) while `go` changes the route as the
 * cover passes edge-on; the case page then lands over it (`useFileLanding`).
 * Returns false when it can't run (reduced motion, or a file already opening): navigate
 * the plain way then.
 */
export function openFile(card: HTMLElement, caseNo: string, go: () => void): boolean {
  if (reducedMotion() || document.getElementById("handoff")?.dataset.file) return false;
  const box = card.getBoundingClientRect();
  const layer = startHandoff();
  layer.dataset.file = "1";

  const file = card.cloneNode(true) as HTMLElement;
  file.removeAttribute("href");
  file.removeAttribute("data-card");
  Object.assign(file.style, {
    position: "absolute",
    left: `${box.left}px`,
    top: `${box.top}px`,
    width: `${box.width}px`,
    height: `${box.height}px`,
    margin: "0",
    transform: "none",
    filter: "none",
    transition: "none",
  });
  layer.append(file);

  const board = file.querySelector<HTMLElement>("[data-board]");
  if (board) board.style.perspective = "1000px";
  const sheets = file.querySelectorAll<HTMLElement>("[data-sheet]");
  const top = sheets[sheets.length - 1];
  if (top) {
    top.style.backgroundImage = RULED;
    // Headed the way an advocate heads an order sheet: the number in pen on the first line.
    const head = document.createElement("span");
    head.className =
      "absolute top-[9px] left-[46px] flex items-baseline gap-2 font-pen text-[16px] font-bold text-pen";
    const label = document.createElement("span");
    label.className = "font-print text-[9px] font-normal tracking-[0.2em] text-print/80 uppercase";
    label.textContent = "Order sheet";
    head.append(label, caseNo);
    top.append(head);
  }
  const cover = file.querySelector<HTMLElement>("[data-cover]");
  if (cover) cover.style.backfaceVisibility = "hidden";

  card.style.visibility = "hidden";
  gsap
    .timeline()
    // Off the desk: it lifts and squares up.
    .to(file, { y: -12, scale: 1.035, duration: 0.3, ease: "spring" }, 0)
    // Untie: the knot pops, then the tape slips off the board.
    .to(
      file.querySelector("[data-knot]"),
      { scale: 0, rotate: 50, autoAlpha: 0, duration: 0.2, ease: "power2.in" },
      0.06,
    )
    .to(
      file.querySelector("[data-tape]"),
      { xPercent: 22, autoAlpha: 0, duration: 0.26, ease: "power2.in" },
      0.16,
    )
    // The cover swings open towards you on its left spine, onto the order sheet.
    .to(
      cover,
      { rotateY: -118, transformOrigin: "0% 50%", duration: 0.56, ease: "power2.inOut" },
      0.3,
    )
    .to(file.querySelector("[data-fold]"), { autoAlpha: 0, duration: 0.12 }, 0.4)
    .call(go, [], 0.62)
    .call(() => card.style.removeProperty("visibility"), [], 0.9);
  return true;
}

/**
 * The case page's half: the open file sweeps past the camera and fades while the page
 * lands, settling up into place, its parts arriving one after another.
 */
export function useFileLanding(page: RefObject<HTMLElement | null>) {
  useLayoutEffect(() => {
    const el = page.current;
    const layer = takeHandoff();
    if (!el || !layer?.dataset.file) return;
    const ctx = gsap.context(() => {
      gsap
        .timeline({ onComplete: () => endHandoff(layer, 0.01) })
        .to(
          layer.firstElementChild,
          { scale: 1.18, y: -30, autoAlpha: 0, duration: 0.5, ease: "power2.in" },
          0,
        )
        .fromTo(
          el,
          { y: 64, autoAlpha: 0 },
          { y: 0, autoAlpha: 1, duration: 0.75, ease: "settle", clearProps: "all" },
          0.1,
        )
        .from(
          el.children,
          { y: 22, autoAlpha: 0, stagger: 0.07, duration: 0.6, ease: "settle", clearProps: "all" },
          0.2,
        );
    });
    return () => {
      ctx.revert();
      releaseHandoff(el, layer);
    };
  }, [page]);
}
