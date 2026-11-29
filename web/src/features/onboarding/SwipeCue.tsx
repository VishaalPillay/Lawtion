import { ChevronUp } from "lucide-react";

/**
 * Bars either side of the arrow, as a share of the 22px bar height: a speech envelope that
 * peaks at the arrow. `delay` makes the wave ripple outward from the centre.
 */
const LEFT = [
  { id: "l4", height: 0.35, delay: 270 },
  { id: "l3", height: 0.55, delay: 180 },
  { id: "l2", height: 0.8, delay: 90 },
  { id: "l1", height: 1, delay: 0 },
];
const RIGHT = [
  { id: "r1", height: 1, delay: 0 },
  { id: "r2", height: 0.8, delay: 90 },
  { id: "r3", height: 0.55, delay: 180 },
  { id: "r4", height: 0.35, delay: 270 },
];

function Bars({ bars }: { bars: typeof LEFT }) {
  return bars.map((bar) => (
    <span
      key={bar.id}
      className="w-[3px] rounded-full bg-ink animate-voice-bar"
      style={{ height: `${bar.height * 22}px`, animationDelay: `${bar.delay}ms` }}
    />
  ));
}

/**
 * The welcome's way in: a little voice wave with an arrow rising out of it. Swiping up
 * anywhere drives the mic zoom (Style 2: big transitions follow the hand); tapping the cue
 * plays the same portal for anyone who cannot swipe.
 */
export function SwipeCue({ onTap }: { onTap: () => void }) {
  return (
    <button
      type="button"
      onClick={onTap}
      className="mx-auto flex flex-col items-center gap-2.5 rounded-[28px] px-4 pt-1 pb-1.5 transition-transform duration-300 ease-spring active:scale-96"
    >
      <span
        aria-hidden="true"
        className="flex h-12 items-center gap-[5px] rounded-full border border-line bg-pill px-5 backdrop-blur-[18px]"
      >
        <Bars bars={LEFT} />
        <span className="mx-1.5 flex size-8 items-center justify-center rounded-full bg-ink text-ground animate-cue-rise">
          <ChevronUp className="size-4" strokeWidth={2.6} />
        </span>
        <Bars bars={RIGHT} />
      </span>
      <span className="text-[17px] font-medium">Swipe up to step inside</span>
    </button>
  );
}
