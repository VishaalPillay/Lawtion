import { describe, expect, it } from "vitest";
import { isNetworkFailure } from "./network";

describe("network failures", () => {
  it("counts no signal and a fetch that could not connect, not a server's answer", () => {
    expect(isNetworkFailure(new Error("Could not reach LAWTION"), false)).toBe(true);
    expect(isNetworkFailure(new TypeError("Failed to fetch"), true)).toBe(true);
    expect(isNetworkFailure(new Error("Could not load your cases"), true)).toBe(false);
  });
});
