/** Register the service worker in production builds only. */
export async function registerServiceWorker() {
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;
  const { registerSW } = await import("virtual:pwa-register");
  // TODO(workstream A): switch to registerType "prompt" + an "Update available" toast.
  registerSW({ immediate: true });
}
