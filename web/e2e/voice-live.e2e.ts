import { expect, test } from "@playwright/test";
import { openCapture, openDemo, setConsent } from "./helpers";

/**
 * The same flow against a real speech provider: run with a server that has a key, e.g.
 *   LAWTION_STT_PROVIDER=groq LAWTION_STT_MODEL=whisper-large-v3-turbo LAWTION_GROQ_API_KEY=...
 *   E2E_LIVE_STT=1 pnpm e2e voice-live
 * Skipped in CI (no keys there).
 */
test.skip(!process.env.E2E_LIVE_STT, "needs a server with a real STT key (E2E_LIVE_STT=1)");

test("speak to the real STT: transcript, confirm, save, client message", async ({ page }) => {
  await openDemo(page);
  await setConsent(page, true);
  await openCapture(page);
  await page.getByRole("button", { name: "Start speaking" }).click();
  await expect(page.getByLabel("What you said")).toContainText(/Ramesh/i, { timeout: 20_000 });
  await expect(page.getByText("Check the entry")).toBeVisible({ timeout: 40_000 });
  await expect(page.getByText("January 2027").first()).toBeVisible();
  await page.getByRole("button", { name: "Confirm and save" }).click();
  await expect(page.getByRole("region", { name: "Message to the client" })).toContainText(
    "ஜனவரி 2027",
  );
});
