import { type ReactNode, useEffect, useRef } from "react";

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
 * Bottom sheet on a native <dialog>: focus is trapped, Escape and the back gesture close it,
 * and the controls sit in the bottom third where a thumb reaches them.
 */
export function Sheet({ open, title, heading, onClose, children }: SheetProps) {
  const ref = useRef<HTMLDialogElement>(null);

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

  return (
    <dialog
      ref={ref}
      aria-label={title}
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="fixed inset-x-0 top-auto bottom-0 m-0 w-full max-w-none bg-transparent p-0 text-ink backdrop:bg-black/70 backdrop:backdrop-blur-[6px]"
    >
      {open && (
        // data-lenis-prevent: the page's smooth scroll takes wheel events for the window;
        // this hands them back so a mouse or trackpad scrolls the sheet itself.
        <div
          data-lenis-prevent
          className="mx-auto max-h-[88svh] max-w-md animate-lift-in overflow-y-auto overscroll-contain rounded-t-[32px] bg-surface px-6 pt-3 pb-[calc(env(safe-area-inset-bottom)+24px)]"
        >
          <div aria-hidden="true" className="mx-auto mb-4 h-1 w-10 rounded-full bg-line" />
          <h2 className="mb-2 text-[34px] leading-[1.05] font-extralight tracking-[-0.04em]">
            {heading ?? title}
          </h2>
          {children}
        </div>
      )}
    </dialog>
  );
}
