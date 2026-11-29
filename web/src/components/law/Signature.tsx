/**
 * The lawyer's signature on the line, and a round CHECKED BY YOU seal: nothing is saved or
 * sent until the lawyer signs off.
 */
export function Signature() {
  return (
    <div aria-hidden="true" className="relative h-[92px]">
      <svg
        aria-hidden="true"
        viewBox="0 0 220 56"
        fill="none"
        className="absolute top-0 left-1 h-14 w-[220px]"
      >
        <path
          d="M6 40 C 18 6, 30 6, 30 30 S 44 52, 56 22 S 72 6, 78 34 C 82 48, 96 44, 104 26 S 122 10, 128 30 C 132 42, 150 44, 166 24 S 196 18, 214 30"
          stroke="var(--color-ink)"
          strokeWidth={2.2}
          strokeLinecap="round"
        />
      </svg>
      <span className="absolute top-[50px] right-[120px] left-0 h-[1.5px] bg-ink" />
      <span className="absolute top-[54px] left-0 text-[13px] font-medium text-ink-dim">
        Signed: you
      </span>
      <span className="absolute top-1 right-1 flex size-[84px] rotate-12 items-center justify-center rounded-full border-[3px] border-stamp text-center text-[11px] leading-[1.3] font-bold tracking-[0.12em] text-stamp">
        CHECKED
        <br />
        BY YOU
      </span>
    </div>
  );
}
