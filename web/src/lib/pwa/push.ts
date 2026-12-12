import { api } from "@/lib/api/client";
import { ok, withSession } from "@/lib/api/session";
import { isIos, isStandalone } from "./install";

/**
 * This phone's notifications (the 7 pm fee reminder). Turning them on is always the lawyer's
 * tap here plus the browser's own permission prompt; nothing is ever sent to the client.
 */
export type PushState =
  | "unsupported" // no service worker or Push API (or a dev build)
  | "install-first" // iPhone: works only once LAWTION is on the Home Screen
  | "blocked" // the lawyer said no in the browser's prompt
  | "off"
  | "on";

export function pushSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    "serviceWorker" in navigator &&
    "PushManager" in window &&
    "Notification" in window
  );
}

async function registration(): Promise<ServiceWorkerRegistration | undefined> {
  if (!pushSupported()) return undefined;
  return navigator.serviceWorker.getRegistration();
}

export async function pushState(): Promise<PushState> {
  if (isIos() && !isStandalone()) return "install-first";
  const reg = await registration();
  if (!reg) return "unsupported";
  if (Notification.permission === "denied") return "blocked";
  return (await reg.pushManager.getSubscription()) ? "on" : "off";
}

/** The VAPID key as `pushManager.subscribe` wants it. */
export function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const base64 = (base64url + "=".repeat((4 - (base64url.length % 4)) % 4))
    .replace(/-/g, "+")
    .replace(/_/g, "/");
  const raw = atob(base64);
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  return bytes;
}

/** "iPhone Safari", "Android Chrome": shown in Settings, never sent to anyone. */
export function deviceLabel(ua = navigator.userAgent): string {
  const device = /iPhone|iPad/.test(ua) ? "iPhone" : /Android/.test(ua) ? "Android" : "Computer";
  const browser = /EdgA?\//.test(ua)
    ? "Edge"
    : /Firefox|FxiOS/.test(ua)
      ? "Firefox"
      : /Chrome|CriOS/.test(ua)
        ? "Chrome"
        : "Safari";
  return `${device} ${browser}`;
}

/** Ask the browser, sign this phone up, and send a test push. Returns the new state. */
export async function turnOn(): Promise<PushState> {
  const reg = await registration();
  if (!reg) return "unsupported";
  const { public_key } = ok(
    await withSession(() => api.GET("/api/push/public-key")),
    "check notifications",
  );
  if (!public_key) throw new Error("Notifications aren't set up on this server (key not set)");
  const permission = await Notification.requestPermission();
  if (permission !== "granted") return permission === "denied" ? "blocked" : "off";
  const sub = await reg.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: keyBytes(public_key),
  });
  const json = sub.toJSON();
  const result = await withSession(() =>
    api.POST("/api/push/subscription", {
      body: {
        endpoint: sub.endpoint,
        keys: { p256dh: json.keys?.p256dh ?? "", auth: json.keys?.auth ?? "" },
        device_label: deviceLabel(),
      },
    }),
  );
  if (!result.response.ok) {
    await sub.unsubscribe();
    throw new Error("Could not turn notifications on. Check your connection and try again.");
  }
  await api.POST("/api/push/test"); // "Notifications are on": proof it works
  return "on";
}

export async function turnOff(): Promise<PushState> {
  const sub = await (await registration())?.pushManager.getSubscription();
  if (sub) {
    await withSession(() =>
      api.DELETE("/api/push/subscription", { body: { endpoint: sub.endpoint } }),
    );
    await sub.unsubscribe();
  }
  return "off";
}

/** A tap on a notification while the app is open: route there without a reload. */
export function listenForPushTaps(go: (url: string) => void) {
  if (!pushSupported()) return;
  navigator.serviceWorker.addEventListener("message", (event: MessageEvent) => {
    const data = event.data as { type?: string; url?: string } | null;
    if (data?.type === "OPEN" && data.url?.startsWith("/")) go(data.url);
  });
}
