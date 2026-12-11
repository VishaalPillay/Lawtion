import { cn } from "@/lib/utils";

/**
 * LAWTION's mark: an advocate's two white bands hanging from the collar. The bands flare a
 * little towards the foot and part at the top, the way real ones fall. Decorative.
 */
export function BandsMark({ className }: { className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 24" className={cn("h-[24px] w-[20px]", className)}>
      <path
        d="M2.2 2.4c2.6-.9 13-.9 15.6 0"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        fill="none"
      />
      <path
        d="M4 4.6h5.1l.5 15.3a1.6 1.6 0 0 1-1.6 1.7H4.9a1.6 1.6 0 0 1-1.6-1.7z"
        fill="currentColor"
      />
      <path
        d="M10.9 4.6H16l.7 15.3a1.6 1.6 0 0 1-1.6 1.7H12a1.6 1.6 0 0 1-1.6-1.7z"
        fill="currentColor"
      />
    </svg>
  );
}

/** The mark alone at the top of a screen. Its name is read out; the name is never printed. */
export function Logo({ className }: { className?: string }) {
  return (
    <span role="img" aria-label="LAWTION" className={cn("inline-flex", className)}>
      <BandsMark className="h-[30px] w-[25px]" />
    </span>
  );
}
