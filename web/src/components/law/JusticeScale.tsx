import { Scribble } from "./Scribble";

const W = 342;
const H = 236;
const PIVOT = { x: 171, y: 44 };
const HALF = 121;
/** Where the balls sit in a pan, relative to the beam end it hangs from. Five at most. */
const SLOTS = [
  [-14, 56],
  [14, 56],
  [0, 35],
  [-30, 50],
  [30, 50],
] as const;

function Pan({ x, y, balls }: { x: number; y: number; balls: number }) {
  return (
    <g>
      <line x1={x} y1={y} x2={x - 34} y2={y + 68} stroke="var(--color-ink)" strokeWidth={1.5} />
      <line x1={x} y1={y} x2={x + 34} y2={y + 68} stroke="var(--color-ink)" strokeWidth={1.5} />
      {SLOTS.slice(0, balls).map(([dx, dy]) => (
        <g key={`${dx},${dy}`} transform={`translate(${x + dx - 12} ${y + dy - 12})`}>
          <circle cx="12" cy="12" r="12" fill="var(--color-capsule)" />
          <path
            d="M4 4 Q12 12 4 20"
            fill="none"
            stroke="var(--color-paper)"
            strokeWidth={1.4}
            strokeDasharray="2 2"
          />
        </g>
      ))}
      <path
        d={`M${x - 44} ${y + 68} Q${x} ${y + 104} ${x + 44} ${y + 68} Z`}
        fill="var(--color-manila)"
        stroke="var(--color-ink)"
        strokeWidth={1.5}
      />
    </g>
  );
}

/**
 * The scales of justice weighing open tasks as cricket balls: your court (you and your
 * clients) on the left, theirs (the opposite party) on the right. The heavier side dips.
 */
export function JusticeScale({ yours, theirs }: { yours: number; theirs: number }) {
  const diff = Math.max(-3, Math.min(3, yours - theirs));
  const a = (diff * 4.6 * Math.PI) / 180;
  const left = { x: PIVOT.x - HALF * Math.cos(a), y: PIVOT.y + HALF * Math.sin(a) };
  const right = { x: PIVOT.x + HALF * Math.cos(a), y: PIVOT.y - HALF * Math.sin(a) };
  const pad = (n: number) => String(n).padStart(2, "0");

  return (
    <section aria-label="Open tasks by whose court" className="relative mt-1 h-[248px]">
      <svg
        aria-hidden="true"
        viewBox={`0 0 ${W} ${H}`}
        className="absolute inset-x-0 top-0 mx-auto h-[236px] w-[342px]"
      >
        <rect x="156" y="62" width="30" height="128" rx="3" fill="var(--color-manila)" />
        {[163, 171, 179].map((x) => (
          <line
            key={x}
            x1={x}
            y1="66"
            x2={x}
            y2="186"
            stroke="var(--color-shelf-edge)"
            strokeWidth={2}
          />
        ))}
        <rect x="148" y="52" width="46" height="12" rx="3" fill="var(--color-manila-deep)" />
        <rect x="140" y="188" width="62" height="12" rx="3" fill="var(--color-manila-deep)" />
        <rect x="126" y="198" width="90" height="14" rx="4" fill="var(--color-shelf-edge)" />
        <circle cx={PIVOT.x} cy={PIVOT.y - 4} r="9" fill="var(--color-ink)" />
        <line
          x1={left.x}
          y1={left.y}
          x2={right.x}
          y2={right.y}
          stroke="var(--color-ink)"
          strokeWidth={4}
          strokeLinecap="round"
        />
        <circle cx={left.x} cy={left.y} r="5" fill="var(--color-ink)" />
        <circle cx={right.x} cy={right.y} r="5" fill="var(--color-ink)" />
        <Pan x={left.x} y={left.y} balls={Math.min(yours, SLOTS.length)} />
        <Pan x={right.x} y={right.y} balls={Math.min(theirs, SLOTS.length)} />
      </svg>

      <p
        className="absolute left-0 flex flex-col items-start"
        style={{ top: Math.round(left.y + 110) }}
      >
        <span className="font-dots text-[44px] leading-[0.9] font-black">{pad(yours)}</span>
        <span className="text-sm font-semibold">your court</span>
      </p>
      <p
        className="absolute right-0 flex flex-col items-end text-ink-dim"
        style={{ top: Math.round(right.y + 110) }}
      >
        <span className="font-dots text-[44px] leading-[0.9] font-black">{pad(theirs)}</span>
        <span className="text-sm font-semibold">their court</span>
      </p>
      <Scribble tilt={-8} className="absolute top-2 left-0 text-[20px]">
        {yours === 0 && theirs === 0
          ? "perfectly balanced"
          : yours >= theirs
            ? "heavier = your move"
            : "ball's with them"}
      </Scribble>
    </section>
  );
}
