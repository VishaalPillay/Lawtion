import { expect, test } from "@playwright/test";
import { claimStreamingStt, openCapture, openDemo, setConsent } from "./helpers";

/**
 * Voice through our own stream, with no API key: the fake mic plays a WAV, the real
 * AudioWorklet sends 16 kHz PCM over `/ws/stt`, and this test plays the server's side of
 * the protocol (web/src/lib/audio/README.md): partials while audio flows, one final on stop.
 */
const FINAL =
  "Ramesh versus Suresh. The matter got adjourned to 14th January for evidence. " +
  "Client has to bring the original sale deed.";

test("speak: live partials, auto-stop, confirm card from the transcript", async ({ page }) => {
  const seen = { frames: 0, bytes: 0, stops: 0, lang: "" };
  await claimStreamingStt(page);
  await page.routeWebSocket(/\/ws\/stt/, (ws) => {
    seen.lang = new URL(ws.url()).searchParams.get("lang") ?? "";
    ws.onMessage((msg) => {
      if (typeof msg === "string") {
        if (JSON.parse(msg).type === "stop") {
          seen.stops += 1;
          ws.send(JSON.stringify({ type: "final", text: FINAL }));
          ws.close();
        }
        return;
      }
      seen.frames += 1;
      seen.bytes += msg.length;
      if (seen.frames === 20) ws.send(JSON.stringify({ type: "partial", text: "Ramesh versus" }));
      if (seen.frames === 50) {
        ws.send(JSON.stringify({ type: "partial", text: FINAL.slice(0, 70) }));
      }
    });
  });

  await openDemo(page);
  await setConsent(page, true);
  await openCapture(page);
  await page.getByRole("button", { name: "Start speaking" }).click();

  const said = page.getByLabel("What you said");
  await expect(said).toContainText("Ramesh versus", { timeout: 15_000 }); // a live partial
  // The WAV ends in silence: the app stops by itself, sends one stop, shows the card.
  await expect(page.getByText("Check the entry")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("14").first()).toBeVisible();
  await expect(page.getByText("January 2027").first()).toBeVisible();
  await expect(page.getByText(/original sale deed/i).first()).toBeVisible();

  expect(seen.stops).toBe(1);
  expect(seen.frames).toBeGreaterThan(50); // ~100 ms frames for the whole recording
  expect(seen.bytes % 2).toBe(0); // Int16 samples
  // The socket asks for one of the server's input languages (lib/audio/sttSocket.ts).
  expect(["en", "hi", "ta", "ta_en", "hi_en"]).toContain(seen.lang);
});

test("no consent: the stream is refused and no audio is sent", async ({ page }) => {
  await claimStreamingStt(page);
  let frames = 0;
  await page.routeWebSocket(/\/ws\/stt/, (ws) => {
    const server = ws.connectToServer(); // the real API refuses without consent
    ws.onMessage((m) => {
      if (typeof m !== "string") frames += 1;
      server.send(m);
    });
  });
  await openDemo(page);
  await setConsent(page, false);
  await openCapture(page);
  await page.getByRole("button", { name: "Start speaking" }).click();
  // Falls back to the phone's recognizer, then typing; never a crash.
  await expect(page.getByRole("button", { name: "Type instead" })).toBeVisible({
    timeout: 20_000,
  });
  expect(frames).toBe(0);
});
