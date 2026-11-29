import { fileURLToPath } from "node:url";
import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end: the built app served by the real API + Postgres, in phone-sized Chromium.
 * The mic is Chrome's fake device playing `e2e/fixtures/adjourned.wav` (synthesized,
 * fictional speech), so the real AudioWorklet and WebSocket client run.
 *
 *   pnpm build && pnpm e2e           # starts the API on :3100 unless E2E_BASE_URL is set
 *   PW_CHANNEL=chrome pnpm e2e       # use the installed Chrome instead of Playwright's
 *
 * iPhone runs the same Chromium with an iPhone viewport and user agent: WebKit can't fake
 * a mic, so real iOS still needs a device test.
 */
const PORT = 3100;
const BASE = process.env.E2E_BASE_URL ?? `http://127.0.0.1:${PORT}`;
const here = (p: string) => fileURLToPath(new URL(p, import.meta.url));
const WAV = here("./e2e/fixtures/adjourned.wav");

const chromium = {
  browserName: "chromium" as const,
  channel: process.env.PW_CHANNEL,
  permissions: ["microphone"],
  launchOptions: {
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      `--use-file-for-fake-audio-capture=${WAV}`,
    ],
  },
};

export default defineConfig({
  testDir: "./e2e",
  testMatch: "*.e2e.ts",
  timeout: 90_000,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: { baseURL: BASE, trace: "retain-on-failure" },
  projects: [
    { name: "pixel-7", use: { ...devices["Pixel 7"], ...chromium } },
    { name: "iphone-14", use: { ...devices["iPhone 14"], ...chromium } },
  ],
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : {
        command: `uv run uvicorn lawtion.main:app --port ${PORT}`,
        cwd: here("../server"),
        url: `${BASE}/api/health`,
        reuseExistingServer: !process.env.CI,
        timeout: 120_000,
        env: { LAWTION_STATIC_DIR: here("./dist") },
      },
});
