import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { holdScroll } from "./smoothScroll";

/** True when the page was allowed to scroll for this event. */
function scrolls(type: "wheel" | "touchmove") {
  const e = new Event(type, { bubbles: true, cancelable: true });
  document.body.dispatchEvent(e);
  return !e.defaultPrevented;
}

describe("holdScroll", () => {
  let now = 1000;
  const pass = (ms: number) => {
    now += ms;
  };
  beforeEach(() => {
    vi.spyOn(performance, "now").mockImplementation(() => now);
  });
  afterEach(() => {
    pass(10_000);
    scrolls("wheel"); // ends any hold left over
    vi.restoreAllMocks();
  });

  it("keeps the page still while held, for a wheel and a finger", () => {
    const release = holdScroll();
    expect(scrolls("wheel")).toBe(false);
    expect(scrolls("touchmove")).toBe(false);
    release();
  });

  it("swallows the rest of the same glide after the release, then lets a new scroll through", () => {
    const release = holdScroll();
    scrolls("wheel");
    release();
    for (let i = 0; i < 20; i++) {
      pass(16);
      expect(scrolls("wheel")).toBe(false);
    }
    pass(200);
    expect(scrolls("wheel")).toBe(true);
    expect(scrolls("wheel")).toBe(true);
  });

  it("lets a finger scroll as soon as it is released", () => {
    holdScroll()();
    expect(scrolls("touchmove")).toBe(true);
  });

  it("lets a wheel scroll at once when no wheel brought it here", () => {
    holdScroll()();
    expect(scrolls("wheel")).toBe(true);
  });

  it("never holds on for good, however long the wheel keeps turning", () => {
    holdScroll(true)();
    expect(scrolls("wheel")).toBe(false);
    for (let t = 0; t < 2600; t += 50) {
      pass(50);
      scrolls("wheel");
    }
    expect(scrolls("wheel")).toBe(true);
  });
});
