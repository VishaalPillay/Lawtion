import { describe, expect, it } from "vitest";
import { demoDiary } from "@/features/diary/diary";
import { courtCounts, courtOf, tasksByCase } from "./tasks";

const diary = demoDiary(new Date(2026, 10, 29, 19, 30));

describe("Tasks", () => {
  it("puts you and your client in your court, the opposite party in theirs", () => {
    expect(courtOf("lawyer")).toBe("yours");
    expect(courtOf("client")).toBe("yours");
    expect(courtOf("opposite_party")).toBe("theirs");
    expect(courtCounts(diary)).toEqual({ yours: 3, theirs: 1 });
  });

  it("groups your court's open tasks by case, soonest hearing first", () => {
    const groups = tasksByCase(diary, "yours");
    expect(groups.map((g) => [g.case.title, g.tasks.length])).toEqual([
      ["Ramesh vs Suresh", 2],
      ["Anita Sharma vs Bright Builders", 1],
    ]);
    expect(tasksByCase(diary, "theirs").map((g) => g.case.title)).toEqual(["Lakshmi vs Karthik"]);
    expect(tasksByCase(diary, "done").map((g) => g.case.title)).toEqual([
      "Joseph vs Chennai Metro Housing",
    ]);
  });

  it("keeps a task ticked on this visit in place", () => {
    const ticked = {
      ...diary,
      tasks: diary.tasks.map((t) => (t.id === "demo-task-1" ? { ...t, done: true } : t)),
    };
    expect(tasksByCase(ticked, "yours")[0]?.tasks).toHaveLength(1);
    expect(tasksByCase(ticked, "yours", new Set(["demo-task-1"]))[0]?.tasks).toHaveLength(2);
  });
});
