import { useState } from "react";
import type { DiaryCase } from "@/features/diary/diary";
import { cn } from "@/lib/utils";
import { type CaseEdit, CaseEditSheet } from "./CaseEditSheet";
import { EditLine } from "./CaseLine";

/**
 * The head of the sheet: the case number, the court and hall it is in, and the matter. They are
 * said here and nowhere else on the file, so this is also where each is added or corrected.
 */
export function CaseHead({ c }: { c: DiaryCase }) {
  const [edit, setEdit] = useState<CaseEdit | null>(null);
  return (
    <header>
      {/* The two sides below are the title; this names the page for a screen reader. */}
      <h1 className="sr-only">{c.title}</h1>
      <div className="relative flex min-h-12 items-center pr-9">
        <p
          className={cn(
            "font-display leading-[1.15] tracking-[-0.015em]",
            // "H.M.O.P. No. 156 of 2025" still keeps to one line.
            c.caseNumber.length > 20 ? "text-[23px]" : "text-[27px]",
            !c.caseNumber && "text-ink-dim",
          )}
        >
          {c.caseNumber || "No case number yet"}
        </p>
        <EditLine
          what="the case number"
          has={!!c.caseNumber}
          onEdit={() => setEdit("number")}
          className="top-1/2 right-0.5 -translate-y-1/2"
        />
      </div>
      <div className="relative flex min-h-12 flex-col justify-center pr-9 text-[17px] leading-[1.4]">
        <p className={c.courtName ? "font-medium" : "text-ink-dim"}>
          {c.courtName || "Court not added yet"}
        </p>
        <p className="text-ink-dim">{c.courtHall || "Hall not added yet"}</p>
        <EditLine
          what="the court"
          has={!!c.courtName}
          onEdit={() => setEdit("court")}
          className="top-1/2 right-0.5 -translate-y-1/2"
        />
      </div>
      {/* Only when one is on record: what a new case is about is kept as its allegations. */}
      {c.category && (
        <div className="relative flex min-h-11 items-center pr-9">
          <p className="text-[17px] leading-[1.4]">
            <span className="text-ink-dim">Matter </span>
            <span className="font-medium">{c.category}</span>
          </p>
          <EditLine
            what="the matter"
            has
            onEdit={() => setEdit("matter")}
            className="top-1/2 right-0.5 -translate-y-1/2"
          />
        </div>
      )}
      <CaseEditSheet c={c} edit={edit} onClose={() => setEdit(null)} />
    </header>
  );
}
