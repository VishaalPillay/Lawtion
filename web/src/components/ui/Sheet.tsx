import { type ReactNode, useEffect, useId, useRef } from "react";

interface SheetProps {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
}

/**
 * Bottom sheet on a native <dialog>: focus is trapped, Escape and the back gesture close it,
 * and the controls sit in the bottom third where a thumb reaches them.
 */
export function Sheet({ open, title, onClose, children }: SheetProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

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
      aria-labelledby={titleId}
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="fixed inset-x-0 top-auto bottom-0 m-0 w-full max-w-none bg-transparent p-0 text-ink backdrop:bg-ink/30 backdrop:backdrop-blur-[2px]"
    >
      {open && (
        <div className="mx-auto max-h-[88svh] max-w-md animate-lift-in overflow-y-auto overscroll-contain rounded-t-[32px] bg-surface px-6 pt-3 pb-[calc(env(safe-area-inset-bottom)+24px)]">
          <div aria-hidden="true" className="mx-auto mb-4 h-1 w-10 rounded-full bg-line" />
          <h2
            id={titleId}
            className="mb-4 text-[28px] leading-[1.1] font-display tracking-[-0.01em]"
          >
            {title}
          </h2>
          {children}
        </div>
      )}
    </dialog>
  );
}
