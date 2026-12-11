import { BandsMark } from "@/components/law/BandsMark";

const STEPS = [
  ["speak.", "after the hearing, in Tamil, Hindi or English"],
  ["check.", "every date, name and amount it heard"],
  ["share.", "the client's update, only by your tap"],
] as const;

/**
 * LAWTION is a phone app; on a laptop or a projector it stands as a phone-width column in
 * the middle, and these two quiet rails tell the room what it is. Decorative: the app itself
 * says all of this, so screen readers skip them.
 */
export function DesktopRails() {
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 hidden lg:block">
      <div className="absolute top-1/2 left-[max(40px,calc(50%-224px-460px))] w-[min(360px,calc(50%-224px-80px))] -translate-y-1/2">
        <span className="flex items-center gap-4">
          <BandsMark className="h-[44px] w-[36px]" />
          <span className="text-[64px] leading-none font-extralight tracking-[-0.05em]">
            lawtion
          </span>
        </span>
        <p className="mt-5 text-[19px] leading-[1.45] font-medium text-ink-dim">
          Your voice munshi for the district court. One screen, one mic, your diary.
        </p>
      </div>
      <ol className="absolute top-1/2 right-[max(40px,calc(50%-224px-460px))] flex w-[min(360px,calc(50%-224px-80px))] -translate-y-1/2 flex-col gap-7 text-right">
        {STEPS.map(([word, line]) => (
          <li key={word}>
            <span className="block font-serif text-[52px] leading-none italic">{word}</span>
            <span className="mt-1.5 block text-[16px] font-medium text-ink-dim">{line}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
