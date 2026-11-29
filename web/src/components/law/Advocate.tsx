import { cn } from "@/lib/utils";

/** A small advocate avatar: black robe and the white collar bands of the Indian bar. */
export function Advocate({ className }: { className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex size-10 shrink-0 items-end justify-center overflow-hidden rounded-full bg-ink",
        className,
      )}
    >
      <svg aria-hidden="true" viewBox="0 0 40 40" className="size-10">
        <circle cx="20" cy="15" r="7" fill="#e3a97a" />
        <path d="M6 40 Q20 22 34 40 Z" fill="#141010" />
        <path d="M17.5 27 L19.6 27 L19.2 36 L16.6 36 Z" fill="var(--color-portal)" />
        <path d="M20.4 27 L22.5 27 L23.4 36 L20.8 36 Z" fill="var(--color-portal)" />
      </svg>
    </span>
  );
}
