import { useEffect, useRef } from "react";
import type { DiaryCase } from "@/features/diary/diary";
import { gsap, reducedMotion, useMotion } from "@/lib/gsap";
import { CaseCard, isDue } from "./CaseCard";

/**
 * The files as a deck you flick through, soonest hearing first: a 3D coverflow on the phone's
 * own scroll-snap (so it swipes natively, with a trackpad too). The card in the middle faces
 * you; the rest turn away and step back into the dark. The next one due is tied in red tape.
 */
export function CaseDeck({ cases, now }: { cases: DiaryCase[]; now: Date }) {
  const track = useRef<HTMLUListElement>(null);
  const firstDue = cases.findIndex((c) => isDue(c, now));

  // Turn each card by how far it sits from the middle of the deck.
  useEffect(() => {
    const el = track.current;
    if (!el || reducedMotion()) return;
    let frame = 0;
    const paint = () => {
      frame = 0;
      const mid = el.scrollLeft + el.clientWidth / 2;
      for (const card of el.querySelectorAll<HTMLElement>("[data-card]")) {
        const li = card.parentElement as HTMLElement;
        const off = (li.offsetLeft + li.offsetWidth / 2 - mid) / li.offsetWidth;
        const o = Math.max(-1.6, Math.min(1.6, off));
        const a = Math.abs(o);
        card.style.transform = `perspective(900px) translateX(${-o * 30}%) translateZ(${-a * 110}px) rotateY(${-o * 34}deg)`;
        // Paper doesn't go see-through: files further back fall into soft shade instead,
        // never so far that they read as black on the black desk.
        card.style.filter = `brightness(${1 - Math.min(a, 1) * 0.28})`;
        li.style.zIndex = String(Math.round(100 - a * 20));
      }
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(paint);
    };
    paint();
    el.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      el.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      cancelAnimationFrame(frame);
    };
  }, []);

  // The deck deals itself in from the right.
  useMotion(track, () => {
    gsap.from("[data-deal]", { xPercent: 70, autoAlpha: 0, duration: 1.1, stagger: 0.08 });
  });

  return (
    <section aria-label="Case files on the shelf" className="-mx-6 mt-3">
      <ul
        ref={track}
        data-lenis-prevent-horizontal
        className="no-scrollbar flex snap-x snap-mandatory gap-3 overflow-x-auto overscroll-x-contain px-[calc((100%-min(74vw,290px))/2)] pt-10 pb-6"
      >
        {cases.map((c, i) => (
          <li
            key={c.id}
            data-deal
            className="relative h-[430px] w-[min(74vw,290px)] shrink-0 snap-center snap-always"
          >
            <CaseCard c={c} now={now} ember={i === firstDue} deck />
          </li>
        ))}
      </ul>
    </section>
  );
}
