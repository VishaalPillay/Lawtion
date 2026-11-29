/** A red cricket ball with its seam: the "ball in your court" counter. */
export function CricketBall({ size = 22, className }: { size?: number; className?: string }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" className={className}>
      <circle cx="12" cy="12" r="11" fill="var(--color-capsule)" />
      <path
        d="M5 5 Q12 12 5 19"
        fill="none"
        stroke="var(--color-paper)"
        strokeWidth={1.4}
        strokeDasharray="2 2"
      />
    </svg>
  );
}
