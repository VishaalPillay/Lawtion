import { afterEach, describe, expect, it, vi } from "vitest";
import { deviceLabel, keyBytes, listenForPushTaps } from "./push";

describe("keyBytes", () => {
  it("reads a base64url VAPID key into bytes", () => {
    expect([...keyBytes("AQID")]).toEqual([1, 2, 3]);
    // - and _ instead of + and /, padding left off.
    expect([...keyBytes("-_8")]).toEqual([251, 255]);
  });
});

describe("deviceLabel", () => {
  it("names the phone and browser plainly", () => {
    const iphone =
      "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1";
    const pixel =
      "Mozilla/5.0 (Linux; Android 15; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36";
    expect(deviceLabel(iphone)).toBe("iPhone Safari");
    expect(deviceLabel(pixel)).toBe("Android Chrome");
  });
});

describe("listenForPushTaps", () => {
  const original = { sw: navigator.serviceWorker };
  afterEach(() => {
    Object.defineProperty(navigator, "serviceWorker", { value: original.sw, configurable: true });
    vi.unstubAllGlobals();
  });

  it("routes a tap from the service worker to an in-app path only", () => {
    const target = new EventTarget();
    Object.defineProperty(navigator, "serviceWorker", { value: target, configurable: true });
    vi.stubGlobal("PushManager", class {});
    vi.stubGlobal("Notification", class {});
    const go = vi.fn();
    listenForPushTaps(go);
    target.dispatchEvent(
      new MessageEvent("message", { data: { type: "OPEN", url: "/cases/c-1?remind=h-1" } }),
    );
    target.dispatchEvent(
      new MessageEvent("message", { data: { type: "OPEN", url: "https://evil.example" } }),
    );
    target.dispatchEvent(new MessageEvent("message", { data: { type: "OTHER", url: "/tasks" } }));
    expect(go.mock.calls).toEqual([["/cases/c-1?remind=h-1"]]);
  });
});
