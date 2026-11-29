import { byNextDate, type Diary, type DiaryCase, type DiaryTask } from "@/features/diary/diary";
import type { Schemas } from "@/lib/api/client";

type TaskOwner = Schemas["TaskOwner"];

/** Whose move it is: yours when you or your client has to act, theirs when the other side does. */
export type Court = "yours" | "theirs";
export type TaskView = Court | "done";

export const courtOf = (owner: TaskOwner): Court =>
  owner === "opposite_party" ? "theirs" : "yours";

export interface CaseTasks {
  case: DiaryCase;
  tasks: DiaryTask[];
}

/**
 * Tasks for one court (open) or all done ones, grouped under their case, soonest hearing
 * first. `keep` holds tasks ticked or unticked on this visit: they stay where they were, so a
 * mis-tap is easy to see and overrule.
 */
export function tasksByCase(
  diary: Diary,
  view: TaskView,
  keep: ReadonlySet<string> = new Set(),
): CaseTasks[] {
  const wanted = diary.tasks.filter((t) =>
    view === "done"
      ? t.done || keep.has(t.id)
      : (!t.done || keep.has(t.id)) && courtOf(t.owner) === view,
  );
  return [...diary.cases]
    .sort(byNextDate)
    .map((c) => ({ case: c, tasks: wanted.filter((t) => t.caseId === c.id) }))
    .filter((g) => g.tasks.length > 0);
}

/** Open tasks on each side of the scale. */
export function courtCounts(diary: Diary): Record<Court, number> {
  const open = diary.tasks.filter((t) => !t.done);
  return {
    yours: open.filter((t) => courtOf(t.owner) === "yours").length,
    theirs: open.filter((t) => courtOf(t.owner) === "theirs").length,
  };
}

export const yourCourtCount = (diary: Diary) => courtCounts(diary).yours;
