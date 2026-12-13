import type { ReactNode } from "react";
import { BackButton } from "./BackButton";

/**
 * A Normal-format app screen (Style 2 Calm): thin title, 24px gutters, room at the bottom
 * for the floating tab bar. `action` sits top-right (one action at most).
 */
export function Page({
  title,
  action,
  back,
  children,
}: {
  title: string;
  action?: ReactNode;
  /** Show the back pill; the value is where it goes with nothing behind this screen. */
  back?: "/" | "/cases";
  children: ReactNode;
}) {
  return (
    <main className="mx-auto max-w-md px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-36">
      {back && <BackButton fallback={back} className="mb-4" />}
      <header className="mb-6 flex min-h-11 items-center justify-between gap-4">
        <h1 className="text-[34px] leading-[1.1] font-display tracking-[-0.01em]">{title}</h1>
        {action}
      </header>
      {children}
    </main>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-[28px] bg-surface p-6 text-[17px] leading-[1.45] text-ink-dim">
      {children}
    </div>
  );
}
