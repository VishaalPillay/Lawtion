import { ArrowUpRight, BookPlus, Gavel, IndianRupee } from "lucide-react";
import type { UnderstandChoice } from "@/lib/api/client";
import { HeardWords, ResultHeader } from "./ResultHeader";

const ICON = {
  new_case: BookPlus,
  hearing_update: Gavel,
  payment: IndianRupee,
} as const;

/**
 * The mic wasn't sure what was meant ("unclear"): ask one short question with a button per
 * reading. Never guesses; each button opens that card, still unsaved.
 */
export function WhichOne({
  transcript,
  choices,
  onPick,
  onEditWords,
  onClose,
}: {
  transcript: string;
  choices: UnderstandChoice[];
  onPick: (choice: UnderstandChoice) => void;
  onEditWords: () => void;
  onClose: () => void;
}) {
  return (
    <main className="mx-auto flex min-h-svh max-w-md flex-col px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+24px)]">
      <ResultHeader
        title="Which did you mean?"
        lead="It could be either. Pick one and check the card; nothing is saved yet."
        onEditWords={onEditWords}
        onClose={onClose}
      />
      <HeardWords transcript={transcript} />

      {/* The question's answers sit in the bottom third, where the thumb is. */}
      <ul className="mt-auto flex flex-col gap-3 pt-6">
        {choices.map((choice) => {
          const Icon = ICON[choice.intent as keyof typeof ICON] ?? ArrowUpRight;
          return (
            <li key={`${choice.intent}-${choice.label}`}>
              <button
                type="button"
                onClick={() => onPick(choice)}
                className="flex min-h-16 w-full items-center gap-4 rounded-[28px] border-[1.5px] border-ink px-5 py-3 text-left text-[17px] font-medium transition-transform duration-300 ease-spring active:scale-[0.98]"
              >
                <Icon aria-hidden="true" className="size-6 shrink-0" />
                <span className="flex-1">{choice.label}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </main>
  );
}
