import { Scribble } from "@/components/law/Scribble";
import { Stamp } from "@/components/law/Stamp";
import { PrimaryButton } from "@/components/ui/PillButton";

/**
 * No signal when the lawyer finished speaking: the words are kept on the phone, not lost.
 * Said plainly, because nothing has reached the diary yet.
 */
export function KeptOnPhone({ onDone }: { onDone: () => void }) {
  return (
    <main className="mx-auto flex min-h-svh max-w-md flex-col px-6 pt-[calc(env(safe-area-inset-top)+56px)] pb-[calc(env(safe-area-inset-bottom)+24px)]">
      <div className="relative rounded-[28px] bg-manila px-6 pt-7 pb-8">
        <Stamp tilt={-8} className="absolute top-5 right-5">
          Pending
        </Stamp>
        <h1 className="pr-24 text-[34px] leading-[1.1] font-display tracking-[-0.01em]">
          Kept on this phone.
        </h1>
        <p className="mt-3 text-[17px] leading-[1.5] font-medium">
          No signal, so LAWTION couldn't read the update yet. Your words are safe here.
        </p>
        <p className="mt-2 text-[15px] leading-[1.5] font-medium text-on-manila-dim">
          It waits on Today. Check it there when you're back online. Nothing reaches the diary until
          you confirm it.
        </p>
        <Scribble tilt={-5} className="mt-5 block text-right">
          filed for later ✦
        </Scribble>
      </div>
      <div className="mt-auto pt-6">
        <PrimaryButton onClick={onDone}>Back to Today</PrimaryButton>
      </div>
    </main>
  );
}
