import { ChevronLeft, X } from "lucide-react";
import { type ReactNode, useState } from "react";
import { TopBar } from "@/components/layout/TopBar";
import { FrostedPill } from "@/components/ui/PillButton";
import { cn } from "@/lib/utils";

/**
 * Top of every mic result screen: back to the words (to fix what was heard) and close, in a
 * bar that stays put while the card scrolls; then the screen's title, and a line under it
 * only where one is needed. Same frame as the confirm card.
 */
export function ResultHeader({
  title,
  lead,
  onEditWords,
  onClose,
  aside,
}: {
  title: ReactNode;
  lead?: ReactNode;
  onEditWords: () => void;
  onClose: () => void;
  /** A stamp or mark beside the title. */
  aside?: ReactNode;
}) {
  return (
    <>
      <TopBar>
        <FrostedPill onClick={onEditWords} className="border-line pl-3">
          <ChevronLeft aria-hidden="true" className="size-[18px]" />
          Edit words
        </FrostedPill>
        <FrostedPill
          onClick={onClose}
          aria-label="Close"
          className="w-11 justify-center border-line px-0"
        >
          <X aria-hidden="true" className="size-5" />
        </FrostedPill>
      </TopBar>
      <div className="mt-3 flex items-start justify-between gap-3">
        <h1 className="text-[34px] leading-[1.1] font-display tracking-[-0.01em]">{title}</h1>
        {aside}
      </div>
      {lead && <p className="mt-1 text-[15px] leading-[1.45] font-medium text-ink-dim">{lead}</p>}
    </>
  );
}

/**
 * What the lawyer said, as heard: the record every value on the screen points back to.
 * `brief` keeps a long one to two lines; a tap shows it all.
 */
export function HeardWords({ transcript, brief = false }: { transcript: string; brief?: boolean }) {
  if (brief) return <BriefWords transcript={transcript} />;
  return (
    <figure className="mt-5 rounded-[28px] bg-surface p-5">
      <figcaption className="text-[13px] font-medium tracking-[0.08em] text-ink-dim uppercase">
        You said
      </figcaption>
      <blockquote className="mt-1 text-[17px] leading-[1.45]">“{transcript}”</blockquote>
    </figure>
  );
}

function BriefWords({ transcript }: { transcript: string }) {
  const [all, setAll] = useState(false);
  return (
    <button
      type="button"
      aria-expanded={all}
      aria-label={all ? "Show less of what you said" : "Show all of what you said"}
      onClick={() => setAll((was) => !was)}
      className="mt-3 block w-full rounded-[12px] text-left outline-none focus-visible:ring-2 focus-visible:ring-ink"
    >
      <span
        className={cn("text-[16px] leading-[1.5] text-ink-dim", all ? "block" : "line-clamp-2")}
      >
        “{transcript}”
      </span>
    </button>
  );
}
