/** Twelve tick marks around the dial, every five seconds. */
const TICKS = Array.from({ length: 12 }, (_, i) => {
  const a = (i * Math.PI) / 6;
  const [s, c] = [Math.sin(a), Math.cos(a)];
  return `M${60 + 54 * s} ${74 - 54 * c} L${60 + 48 * s} ${74 - 48 * c}`;
}).join(" ");

/**
 * A court-clerk stopwatch, its red hand swept to twenty seconds: how long a diary entry takes
 * from the corridor.
 */
export function Stopwatch({ seconds = 20, className }: { seconds?: number; className?: string }) {
  const a = (seconds / 60) * 2 * Math.PI;
  const hand = { x: 60 + 44 * Math.sin(a), y: 74 - 44 * Math.cos(a) };
  const large = seconds > 30 ? 1 : 0;
  return (
    <svg aria-hidden="true" viewBox="0 0 120 134" className={className}>
      <rect x="52" y="0" width="16" height="9" rx="2" fill="var(--color-ink)" />
      <rect x="57" y="8" width="6" height="10" fill="var(--color-ink)" />
      <rect
        x="92"
        y="14"
        width="10"
        height="7"
        rx="2"
        fill="var(--color-ink)"
        transform="rotate(40 97 17)"
      />
      <circle
        cx="60"
        cy="74"
        r="56"
        fill="var(--color-paper)"
        stroke="var(--color-ink)"
        strokeWidth={3}
      />
      <path
        d={`M60 74 L60 30 A44 44 0 ${large} 1 ${hand.x} ${hand.y} Z`}
        fill="var(--color-capsule)"
        opacity={0.18}
      />
      <path d={TICKS} stroke="var(--color-ink)" strokeWidth={2} strokeLinecap="round" />
      <line
        x1="60"
        y1="74"
        x2={hand.x}
        y2={hand.y}
        stroke="var(--color-capsule)"
        strokeWidth={3}
        strokeLinecap="round"
      />
      <circle cx="60" cy="74" r="5" fill="var(--color-ink)" />
    </svg>
  );
}
