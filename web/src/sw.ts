/// <reference lib="webworker" />
import { clientsClaim } from "workbox-core";
import {
  cleanupOutdatedCaches,
  createHandlerBoundToURL,
  precacheAndRoute,
} from "workbox-precaching";
import { NavigationRoute, registerRoute } from "workbox-routing";

declare let self: ServiceWorkerGlobalScope;

// App shell: precache the built assets so the PWA opens with no network.
precacheAndRoute(self.__WB_MANIFEST);
cleanupOutdatedCaches();

// SPA navigation fallback; never intercept the API or speech socket.
registerRoute(
  new NavigationRoute(createHandlerBoundToURL("index.html"), {
    denylist: [/^\/api\//, /^\/ws\//],
  }),
);

// A new version waits until the lawyer taps Update (never mid-recording): the page posts
// SKIP_WAITING, then reloads once the new worker takes over.
self.addEventListener("message", (event) => {
  if (event.data?.type === "SKIP_WAITING") void self.skipWaiting();
});
clientsClaim();

// --- The lawyer's reminders (ARCHITECTURE §12): the 7 pm fee push so far. ---------------

interface PushPayload {
  title: string;
  body: string;
  url: string;
  tag: string;
}

function readPush(event: PushEvent): PushPayload {
  const fallback = { title: "LAWTION", body: "Open your diary.", url: "/", tag: "lawtion" };
  try {
    return { ...fallback, ...(event.data?.json() as Partial<PushPayload>) };
  } catch {
    return fallback;
  }
}

// Only a path in this app: a push can never send the lawyer anywhere else.
function inApp(url: string): string {
  const target = new URL(url, self.location.origin);
  return target.origin === self.location.origin ? target.pathname + target.search : "/";
}

self.addEventListener("push", (event) => {
  const push = readPush(event);
  event.waitUntil(
    self.registration.showNotification(push.title, {
      body: push.body,
      tag: push.tag,
      icon: "/icons/icon-192.png",
      data: { url: inApp(push.url) },
    }),
  );
});

// A tap opens the app on that screen. An open window is routed in place (a full reload
// can drop the mic permission on iOS); with none open, a new one starts there.
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = inApp((event.notification.data as { url?: string } | null)?.url ?? "/");
  event.waitUntil(
    (async () => {
      const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      const open = windows[0];
      if (open) {
        await open.focus();
        open.postMessage({ type: "OPEN", url });
        return;
      }
      await self.clients.openWindow(url);
    })(),
  );
});
