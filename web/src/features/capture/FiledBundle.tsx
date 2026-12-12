import { format } from "date-fns";
import { FileBoard, OutcomeStamp, PenLine, Printed, Tape } from "@/features/cases/paper";
import type { NewCase } from "@/features/diary/diary";
import { shortCaseNo } from "@/features/diary/format";

/**
 * The new case as the court bundle it is about to become: the buff cover written in pen, the
 * ember tape not yet knotted, the FILED stamp not yet on. Never shown in place: it waits out
 * of sight, and filing (`fileIt`) copies it onto the hand-off layer, where the card folds into
 * it, the tape is tied and the stamp thumped on before it is thrown to the Cases shelf.
 */
export function FiledBundle({ file }: { file: NewCase }) {
  return (
    <div
      data-bundle-src
      aria-hidden="true"
      className="pointer-events-none invisible fixed top-0 left-0 w-[min(calc(100vw-48px),380px)]"
    >
      <FileBoard id="a-new-file" sheets={2} coverClassName="pt-4 pr-5 pb-6 pl-8">
        <span className="flex flex-col gap-1 pr-24">
          <Printed>In the court of</Printed>
          <span className="truncate font-pen text-[15px] leading-tight font-bold text-pen">
            {file.courtName || " "}
          </span>
        </span>
        <span className="mt-3 flex items-baseline gap-2">
          <Printed>No.</Printed>
          {file.caseNumber ? (
            <span className="font-pen text-[27px] leading-none font-bold tracking-[-0.01em] text-pen">
              {shortCaseNo(file.caseNumber)}
            </span>
          ) : (
            <span className="font-pen text-[17px] leading-none text-pencil">no number yet</span>
          )}
        </span>
        <span className="mt-3.5 flex flex-col">
          <PenLine size="lg" label="Petitioner">
            {file.petitioner}
          </PenLine>
          <Printed className="my-1.5 self-center text-[9px]">— Versus —</Printed>
          <PenLine size="lg" label="Respondent">
            {file.respondent}
          </PenLine>
        </span>
        <span className="mt-7 block">
          <Tape red knotAt={0.78} tied={false} />
        </span>
        <span data-filed className="absolute top-[30%] right-4 z-[4] opacity-0">
          <OutcomeStamp tilt={-9}>
            <span className="block text-center text-[21px] tracking-[0.24em]">Filed</span>
            <span className="mt-1 block text-center text-[8.5px] tracking-[0.1em]">
              {format(new Date(), "EEEE, d MMMM yyyy")}
            </span>
          </OutcomeStamp>
        </span>
      </FileBoard>
    </div>
  );
}
