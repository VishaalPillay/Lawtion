import { afterEach, describe, expect, it, vi } from "vitest";
import { hasOnboarded, markOnboarded, resetOnboarding } from "./onboarding";

describe("onboarding flag", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    resetOnboarding();
  });

  it("shows the welcome on first open and not after it is finished", () => {
    expect(hasOnboarded()).toBe(false);
    markOnboarded();
    expect(hasOnboarded()).toBe(true);
  });

  it("never crashes when storage is blocked (private mode)", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(() => markOnboarded()).not.toThrow();
    expect(hasOnboarded()).toBe(false);
  });
});
