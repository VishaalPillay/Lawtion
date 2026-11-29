import { cn } from "@/lib/utils";

interface GlassCapsuleProps {
  /** One short line above the number ("Tomorrow"). */
  label: string;
  value: string | number;
  /** What the number means, in a word or two ("hearings"). */
  unit: string;
  className?: string;
}

/**
 * Style 2 GlassCapsule: an upright pill of slowly drifting, blurred light holding the one
 * number a Calm screen is about. One per screen, never in a grid.
 */
export function GlassCapsule({ label, value, unit, className }: GlassCapsuleProps) {
  return (
    <section
      aria-label={`${label}: ${value} ${unit}`}
      className={cn(
        "relative flex h-[208px] w-[136px] shrink-0 flex-col items-center justify-center overflow-hidden rounded-full bg-capsule text-on-capsule",
        className,
      )}
    >
      <span
        aria-hidden="true"
        className="absolute top-[110px] -left-10 size-36 rounded-full bg-glow-warm blur-[36px] animate-drift"
      />
      <span
        aria-hidden="true"
        className="absolute -top-6 left-12 size-28 rounded-full bg-glow-amber blur-[36px] animate-drift [animation-delay:-3s]"
      />
      <span
        aria-hidden="true"
        className="absolute top-[150px] left-16 size-24 rounded-full bg-glow-cool opacity-80 blur-[36px] animate-drift [animation-delay:-6s]"
      />
      <span aria-hidden="true" className="absolute inset-0 rounded-full border border-white/45" />
      <span aria-hidden="true" className="relative text-[15px] font-medium">
        {label}
      </span>
      <span
        aria-hidden="true"
        className="relative text-[88px] leading-none font-light tracking-[-0.05em] tabular-nums"
      >
        {value}
      </span>
      <span aria-hidden="true" className="relative text-[15px] font-medium">
        {unit}
      </span>
    </section>
  );
}
