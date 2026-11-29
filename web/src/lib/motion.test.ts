import { describe, expect, it } from "vitest";
import { cubicBezier, easePortal, smoothstep } from "./motion";

describe("motion curves", () => {
  it("portal easing starts at 0, ends at 1 and gathers slowly first", () => {
    expect(easePortal(0)).toBeCloseTo(0, 4);
    expect(easePortal(1)).toBeCloseTo(1, 4);
    expect(easePortal(0.25)).toBeLessThan(0.1);
    expect(easePortal(0.75)).toBeGreaterThan(0.9);
  });

  it("a linear bezier is the identity", () => {
    const linear = cubicBezier(0.25, 0.25, 0.75, 0.75);
    for (const x of [0, 0.2, 0.5, 0.8, 1]) expect(linear(x)).toBeCloseTo(x, 3);
  });

  it("smoothstep clamps outside its edges", () => {
    expect(smoothstep(0.2, 0.4, 0)).toBe(0);
    expect(smoothstep(0.2, 0.4, 1)).toBe(1);
    expect(smoothstep(0, 1, 0.5)).toBeCloseTo(0.5, 5);
  });
});
