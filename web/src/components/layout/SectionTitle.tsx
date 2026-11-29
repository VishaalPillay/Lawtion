import type { ReactNode } from "react";

/** A section heading in a Calm screen: light title, optional meta line, one action right. */
export function SectionTitle({
  title,
  meta,
  action,
}: {
  title: string;
  meta?: string;
  action?: ReactNode;
}) {
  return (
    <div className="mb-2 flex items-end justify-between gap-4">
      <div>
        <h2 className="text-[21px] leading-[1.2] font-light tracking-[-0.01em]">{title}</h2>
        {meta && <p className="text-[15px] leading-[1.45] font-medium text-ink-dim">{meta}</p>}
      </div>
      {action}
    </div>
  );
}
