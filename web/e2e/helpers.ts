import { expect, type Page } from "@playwright/test";

/** Welcome screen -> the seeded, fictional demo diary (a fresh workspace per test). */
export async function openDemo(page: Page) {
  // Asked for as soon as the welcome shows, so listen before going there.
  const session = page.waitForResponse((r) => r.url().endsWith("/api/session/demo") && r.ok());
  await page.goto("/");
  await page.getByRole("button", { name: "Swipe up to step inside" }).click();
  await session; // the workspace (and its cookie) exists before any screen uses it
  await expect(page).toHaveURL(/\/$/);
}

/** Turn AI consent on or off in Settings. */
export async function setConsent(page: Page, on: boolean) {
  await page.goto("/settings");
  // Read the switch only once the workspace has loaded: before that it shows "off", and a
  // click would flip the real value (demo diaries start with AI on).
  await page.waitForLoadState("networkidle");
  const toggle = page.locator('[aria-labelledby="ai-consent-label"]');
  if ((await toggle.getAttribute("aria-checked")) !== String(on)) await toggle.click();
  await expect(toggle).toHaveAttribute("aria-checked", String(on));
}

/** Pretend the server has a streaming STT key, so the app picks the stream engine. */
export async function claimStreamingStt(page: Page) {
  await page.route("**/api/capabilities", async (route) => {
    const res = await route.fetch();
    const body = await res.json();
    body.stt = { provider: "test", configured: true, detail: null };
    await route.fulfill({ response: res, json: body });
  });
}

/** Open the capture screen once its data (capabilities) has loaded, as a person would see it. */
export async function openCapture(page: Page) {
  await page.goto("/capture");
  await page.waitForLoadState("networkidle"); // the engine is picked from /api/capabilities
}
