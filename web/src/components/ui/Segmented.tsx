import { useLayoutEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

interface SegmentedProps<T extends string> {
  label: string;
  options: { value: T; label: string }[];
  value: T | null;
  onChange: (value: T) => void;
  className?: string;
}

/**
 * Style 2 segmented pill: frosted track, the chosen segment filled with accent. The fill is
 * one thumb that slides (with a little spring) to the segment tapped, so a change reads as a
 * move, not a swap. Segments can be different widths: the thumb takes the chosen one's box.
 */
export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
  className,
}: SegmentedProps<T>) {
  const buttons = useRef(new Map<T, HTMLButtonElement>());
  const [thumb, setThumb] = useState<{ left: number; width: number } | null>(null);
  /** No slide on the first paint: the thumb starts where it belongs. */
  const [placed, setPlaced] = useState(false);

  useLayoutEffect(() => {
    const place = () => {
      const el = value === null ? undefined : buttons.current.get(value);
      setThumb(el ? { left: el.offsetLeft, width: el.offsetWidth } : null);
    };
    place();
    const frame = requestAnimationFrame(() => setPlaced(true));
    const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(place) : null;
    for (const el of buttons.current.values()) observer?.observe(el);
    return () => {
      cancelAnimationFrame(frame);
      observer?.disconnect();
    };
  }, [value]);

  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={cn(
        "relative flex gap-1 rounded-full border border-line bg-pill p-1 backdrop-blur-[18px]",
        className,
      )}
    >
      {thumb && (
        <span
          aria-hidden="true"
          className={cn(
            "absolute top-1 bottom-1 left-0 rounded-full bg-accent",
            placed &&
              "transition-[transform,width] duration-500 ease-spring motion-reduce:transition-none",
          )}
          style={{ width: thumb.width, transform: `translateX(${thumb.left}px)` }}
        />
      )}
      {options.map((o) => {
        const on = o.value === value;
        return (
          // biome-ignore lint/a11y/useSemanticElements: a segmented pill, not a list of native radios.
          <button
            key={o.value}
            ref={(el) => {
              if (el) buttons.current.set(o.value, el);
              else buttons.current.delete(o.value);
            }}
            type="button"
            role="radio"
            aria-checked={on}
            onClick={() => onChange(o.value)}
            className={cn(
              "relative min-h-11 flex-1 rounded-full px-3 text-[15px] font-medium transition-colors duration-300",
              on ? "text-on-accent" : "text-ink",
              // Before the thumb is measured, the chosen segment fills itself.
              on && !thumb && "bg-accent",
            )}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
