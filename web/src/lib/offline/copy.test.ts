import { afterEach, describe, expect, it } from "vitest";
import { diaryCopy, forgetLocalData, keepDiaryCopy } from "./copy";

describe("the diary kept on this phone", () => {
  afterEach(() => localStorage.clear());

  it("keeps the last diary with when it was saved, and forgets it on delete", async () => {
    keepDiaryCopy({ demo: true, cases: [], tasks: [] });
    const kept = diaryCopy<{ demo: boolean }>();
    expect(kept?.diary.demo).toBe(true);
    expect(Number.isNaN(Date.parse(kept?.savedAt ?? ""))).toBe(false);
    await forgetLocalData();
    expect(diaryCopy()).toBeNull();
  });
});
