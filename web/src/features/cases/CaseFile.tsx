import type { DiaryCase } from "@/features/diary/diary";
import { CaseCard } from "./CaseCard";
import { wobble } from "./paper";

/** How far each file sits below the one before it once they pile up. */
const STEP = 12;

/**
 * A file in the register: the same tied bundle as the deck, each laid down a touch crooked
 * the way files land on a desk. They stick as you scroll, each sliding over the last, so the
 * register piles up (CasesPage settles the covered ones back into the shadow of the pile).
 */
export function CaseFile({
  c,
  now,
  index,
  ember = false,
}: {
  c: DiaryCase;
  now: Date;
  index: number;
  ember?: boolean;
}) {
  return (
    <li
      data-stack
      className="sticky h-[430px] pt-7"
      style={{ top: `calc(env(safe-area-inset-top) + 4px + ${Math.min(index, 6) * STEP}px)` }}
    >
      <div
        className="h-full origin-top"
        style={{ transform: `rotate(${(wobble(c.id, 11) - 0.5) * 1.6}deg)` }}
      >
        <CaseCard c={c} now={now} ember={ember} />
      </div>
    </li>
  );
}
