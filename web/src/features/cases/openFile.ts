import { type RefObject, useLayoutEffect } from "react";
import { gsap, reducedMotion } from "@/lib/gsap";
import { endHandoff, releaseHandoff, startHandoff, takeHandoff } from "@/lib/handoff";

/**
 * Opening a file from the deck or the search results, the way a bundle is opened on a desk: it
 * lifts, the knot pops and the tape slips off, and the cover swings open on its spine onto
 * the first sheet inside. A copy of the file plays this on the hand-off layer (so the
 * deck's 3D turn and the scroll box can't clip it) while `go` changes the route as the
 * cover passes edge-on; that sheet then grows into the case page (`useFileLanding`).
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
    top.dataset.top = "1";
    top.style.transform = "none";
    top.style.backgroundColor = "var(--color-leaf)";
    // Headed with the case number, as the page it grows into is.
    const head = document.createElement("span");
    head.className =
      "absolute top-6 left-5 font-display text-[25px] leading-[1.25] tracking-[-0.015em] text-print";
    head.textContent = caseNo;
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
    // The cover swings open towards you on its left spine, onto the first sheet.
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
 * The case page's half: the sheet in the open file becomes the page. The page starts exactly
 * over that sheet, at its size, and grows until the file fills the screen, while the writing
 * on it comes in line by line. One object the whole way, never a cut to another screen.
 */
export function useFileLanding(page: RefObject<HTMLElement | null>) {
  useLayoutEffect(() => {
    const el = page.current;
    const layer = takeHandoff();
    if (!el || !layer?.dataset.file) return;
    const file = el.querySelector<HTMLElement>("[data-file]");
    const front = el.querySelector<HTMLElement>("[data-front]");
    const sheet = layer.querySelector<HTMLElement>("[data-top]");
    if (!file || !front || !sheet) return endHandoff(layer);

    const from = sheet.getBoundingClientRect();
    const board = file.getBoundingClientRect();
    const to = front.getBoundingClientRect();
    const scale = from.width / to.width;
    const inX = to.left - board.left;
    const inY = to.top - board.top;
    // The route change puts the new page at its top, perhaps a frame from now.
    const boardTop = board.top + window.scrollY;
    const ctx = gsap.context(() => {
      gsap
        .timeline({ onComplete: () => endHandoff(layer, 0.01) })
        .fromTo(
          file,
          {
            transformOrigin: "0 0",
            x: from.left - inX * scale - board.left,
            y: from.top - inY * scale - boardTop,
            scale,
            // Only as much of the page as the sheet in the file showed.
            clipPath: `inset(${inY}px ${inX}px ${Math.max(0, board.height - inY - from.height / scale)}px ${inX}px)`,
          },
          {
            x: 0,
            y: 0,
            scale: 1,
            clipPath: "inset(0px 0px 0px 0px)",
            duration: 0.7,
            ease: "settle",
            clearProps: "all",
          },
          0,
        )
        .to(layer, { opacity: 0, duration: 0.14, ease: "none" }, 0)
        .from(el.firstElementChild, { autoAlpha: 0, duration: 0.4, clearProps: "all" }, 0.3)
        .from(
          front.querySelectorAll("[data-lines] > *"),
          { y: 14, autoAlpha: 0, stagger: 0.09, duration: 0.5, ease: "settle", clearProps: "all" },
          0.12,
        );
    });
    return () => {
      ctx.revert();
      releaseHandoff(el, layer);
    };
  }, [page]);
}
