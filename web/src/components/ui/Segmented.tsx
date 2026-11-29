import { cn } from "@/lib/utils";

interface SegmentedProps<T extends string> {
  label: string;
  options: { value: T; label: string }[];
  value: T | null;
  onChange: (value: T) => void;
  className?: string;
}

/** Style 2 segmented pill: frosted track, the chosen segment filled with accent. */
export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
  className,
}: SegmentedProps<T>) {
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={cn(
        "flex gap-1 rounded-full border border-line bg-pill p-1 backdrop-blur-[18px]",
        className,
      )}
    >
      {options.map((o) => {
        const on = o.value === value;
        return (
          // biome-ignore lint/a11y/useSemanticElements: a segmented pill, not a list of native radios.
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={on}
            onClick={() => onChange(o.value)}
            className={cn(
              "min-h-11 flex-1 rounded-full px-3 text-[15px] font-medium transition-colors duration-300",
              on ? "bg-accent text-on-accent" : "text-ink",
            )}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
