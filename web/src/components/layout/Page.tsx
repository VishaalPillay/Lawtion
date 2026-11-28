import type { ReactNode } from "react";

export function Page({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="mx-auto max-w-md px-4 pt-[calc(env(safe-area-inset-top)+1rem)] pb-28">
      <h1 className="mb-4 text-2xl font-bold tracking-tight">{title}</h1>
      {children}
    </main>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-cream-200 bg-cream-100 p-6 text-center text-navy-500">
      {children}
    </div>
  );
}
