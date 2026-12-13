import { type ReactNode, useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { reducedMotion } from "@/lib/gsap";

/** Let go past this far down (or flicked this fast, px per ms) and the sheet closes. */
const FAR = 110;
const FAST = 0.5;
const SLIDE_MS = 220;
/** A finger that moved less than this is still a tap. */
const SLOP = 6;

/** Slides the sheet off the bottom, then closes it. */
function slideAway(panel: HTMLElement, onClose: () => void) {
  if (panel.dataset.leaving) return;
  if (reducedMotion()) return onClose();
  panel.dataset.leaving = "1";
  // The entrance holds its last frame, which would win over the styles set here.
  panel.style.animation = "none";
  panel.style.transition = `transform ${SLIDE_MS}ms ease-in`;
  panel.getBoundingClientRect(); // start from where it is now
  panel.style.transform = "translateY(100%)";
  window.setTimeout(onClose, SLIDE_MS);
}

/**
 * Swiping the sheet down closes it, from anywhere on it: it follows the finger, and goes back
 * if let go early. While what is in it is scrolled, a swipe scrolls, as it should; only from
 * its top does a pull down move the sheet. A mouse can drag it by the handle.
 */
function swipeToClose(panel: HTMLElement, onClose: () => void) {
  let start: { x: number; y: number; at: number } | null = null;
  let dragging = false;
  let dy = 0;

  const begin = (x: number, y: number, at: number) => {
    start = { x, y, at };
    dragging = false;
    dy = 0;
  };
  /** True once the sheet is what is moving. */
  const move = (x: number, y: number) => {
    if (!start || panel.dataset.leaving) return false;
    dy = y - start.y;
    if (!dragging) {
      const dx = Math.abs(x - start.x);
      if (Math.max(dx, Math.abs(dy)) < SLOP) return false;
      if (dy <= dx) {
        // Up or sideways first: theirs to scroll or select with, until the next touch.
        start = null;
        return false;
      }
      dragging = true;
      panel.style.animation = "none";
      panel.style.transition = "none";
    }
    panel.style.transform = `translateY(${Math.max(0, dy)}px)`;
    return true;
  };
  const end = (at: number) => {
    if (dragging && start) {
      if (dy > FAR || (dy > 24 && dy / Math.max(1, at - start.at) > FAST)) {
        slideAway(panel, onClose);
      } else {
        panel.style.transition = `transform ${SLIDE_MS}ms var(--ease-settle)`;
        panel.style.transform = "none";
      }
    }
    start = null;
  };

  const onTouchStart = (e: TouchEvent) => {
    const touch = e.touches[0];
    const box = (e.target as Element).closest("textarea");
    if (!touch || e.touches.length > 1 || panel.scrollTop > 0 || (box && box.scrollTop > 0)) {
      start = null;
      return;
    }
    begin(touch.clientX, touch.clientY, e.timeStamp);
  };
  const onTouchMove = (e: TouchEvent) => {
    const touch = e.touches[0];
    if (touch && move(touch.clientX, touch.clientY) && e.cancelable) e.preventDefault();
  };
  const onTouchEnd = (e: TouchEvent) => {
    end(e.timeStamp);
    dragging = false; // no click follows a swipe
  };

  const handle = panel.querySelector<HTMLElement>("[data-handle]");
  const onPointerDown = (e: PointerEvent) => {
    if (e.pointerType !== "mouse" || e.button !== 0) return;
    handle?.setPointerCapture(e.pointerId);
    begin(e.clientX, e.clientY, e.timeStamp);
  };
  const onPointerMove = (e: PointerEvent) => {
    if (e.pointerType === "mouse") move(e.clientX, e.clientY);
  };
  const onPointerUp = (e: PointerEvent) => {
    if (e.pointerType === "mouse") end(e.timeStamp);
  };
  // A drag that ends on the handle is not a press of it.
  const onClick = (e: MouseEvent) => {
    if (dragging) e.stopPropagation();
    else slideAway(panel, onClose);
    dragging = false;
  };

  const off = new AbortController();
  const { signal } = off;
  panel.addEventListener("touchstart", onTouchStart, { passive: true, signal });
  panel.addEventListener("touchmove", onTouchMove, { passive: false, signal });
  panel.addEventListener("touchend", onTouchEnd, { signal });
  panel.addEventListener("touchcancel", onTouchEnd, { signal });
  handle?.addEventListener("pointerdown", onPointerDown, { signal });
  handle?.addEventListener("pointermove", onPointerMove, { signal });
  handle?.addEventListener("pointerup", onPointerUp, { signal });
  handle?.addEventListener("click", onClick, { signal });
  return () => off.abort();
}

interface SheetProps {
  open: boolean;
  /** The sheet's name, read out. */
  title: string;
  /** What the heading shows, when it is styled differently from the plain name. */
  heading?: ReactNode;
  onClose: () => void;
  children: ReactNode;
}

/**
 * Bottom sheet on a native <dialog>: focus is trapped, and a swipe down, a tap above it, its
 * handle, Escape and the back gesture all close it without saving. The controls sit in the bottom third where a thumb reaches them. Drawn straight on
 * <body>, so a sheet opened from a paper page doesn't take the paper's colours.
 */
export function Sheet({ open, title, heading, onClose, children }: SheetProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  /** The press began outside the sheet, so it isn't a drag out of one of its fields. */
  const pressedOutside = useRef(false);
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      if (typeof dialog.showModal === "function") dialog.showModal();
      else dialog.setAttribute("open", "");
    } else if (!open && dialog.open) {
      if (typeof dialog.close === "function") dialog.close();
      else dialog.removeAttribute("open");
    }
  }, [open]);

  useEffect(() => {
    if (open && panel.current) return swipeToClose(panel.current, () => close.current());
  }, [open]);

  return createPortal(
    // biome-ignore lint/a11y/useKeyWithClickEvents: Escape and the Close handle are the keyboard's way.
    <dialog
      ref={ref}
      aria-label={title}
      onClose={() => {
        // The browser says "closed" a moment later: by then it may have been opened again.
        if (!ref.current?.open) onClose();
      }}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      // Only the dark around the sheet is the dialog itself; everything else is inside it.
      onPointerDown={(e) => {
        pressedOutside.current = e.target === ref.current;
      }}
      onClick={(e) => {
        if (e.target !== ref.current || !pressedOutside.current || !panel.current) return;
        slideAway(panel.current, () => close.current());
      }}
      className="fixed inset-x-0 top-auto bottom-0 m-0 w-full max-w-none bg-transparent p-0 text-ink backdrop:bg-black/70 backdrop:backdrop-blur-[6px]"
    >
      {open && (
        // data-lenis-prevent: the page's smooth scroll takes wheel events for the window;
        // this hands them back so a mouse or trackpad scrolls the sheet itself.
        <div
          ref={panel}
          data-lenis-prevent
          className="relative mx-auto max-h-[88svh] max-w-md animate-lift-in overflow-y-auto overscroll-contain rounded-t-[32px] bg-surface px-6 pt-3 pb-[calc(env(safe-area-inset-bottom)+24px)]"
        >
          <div aria-hidden="true" className="mx-auto mb-4 h-1 w-10 rounded-full bg-line" />
          <h2 className="mb-2 text-[34px] leading-[1.05] font-extralight tracking-[-0.04em]">
            {heading ?? title}
          </h2>
          {children}
          {/* Last, so opening the sheet still lands on its first field. */}
          <button
            type="button"
            data-handle
            aria-label="Close"
            className="absolute top-0 left-1/2 h-8 w-28 -translate-x-1/2 cursor-grab touch-none rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ink"
          />
        </div>
      )}
    </dialog>,
    document.body,
  );
}
