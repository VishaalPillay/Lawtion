import { afterEach, describe, expect, it, vi } from "vitest";
import { hasOnboarded, markOnboarded, resetOnboarding } from "./onboarding";

function installed(yes: boolean) {
  // jsdom has no matchMedia: stand one in that answers the display-mode query.
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: yes && query.includes("standalone"),
    media: query,
  }));
}

describe("onboarding flag", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    resetOnboarding();
  });

  it("in a browser tab, shows the welcome on every new visit (session only)", () => {
    installed(false);
    expect(hasOnboarded()).toBe(false);
    markOnboarded();
    expect(hasOnboarded()).toBe(true); // same visit: straight to the diary
    expect(window.localStorage.getItem("lawtion.onboarded.v1")).toBeNull();
    window.sessionStorage.clear(); // a new tab or browser session
    expect(hasOnboarded()).toBe(false);
  });

  it("installed on the home screen, shows the welcome only the first time", () => {
    installed(true);
    markOnboarded();
    window.sessionStorage.clear(); // the app is opened again later
    expect(hasOnboarded()).toBe(true);
  });

  it("never crashes when storage is blocked (private mode)", () => {
    installed(false);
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
