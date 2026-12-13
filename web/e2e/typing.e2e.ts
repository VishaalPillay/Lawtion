import { expect, test } from "@playwright/test";
import { openDemo } from "./helpers";

// The zero-key, zero-voice path: it must always work (hackathon rule).
test("type an update, confirm, save, draft the client message", async ({ page }) => {
  await openDemo(page);
  await page.goto("/capture");
  await page.getByRole("button", { name: "Type instead" }).click();
  await page
    .locator("textarea")
    .fill(
      "Ramesh versus Suresh, adjourned to 18th January 2027 for evidence. " +
        "Client has to bring the rent receipts. I need to file the memo of appearance.",
    );
  await page.getByRole("button", { name: "Understand it" }).click();

  await expect(page.getByText("Check the entry")).toBeVisible();
  await expect(page.getByText("January 2027").first()).toBeVisible();
  await expect(page.getByRole("radio", { name: "Adjourned" })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  await expect(page.getByText("O.S. No. 412 of 2025")).toBeVisible(); // matched by the names

  await page.getByRole("button", { name: "Confirm and save" }).click();
  const message = page.getByRole("region", { name: "Message to the client" });
  // The server's message: Tamil, with the client's task translated from the lexicon.
  await expect(message).toContainText("வாடகை ரசீதுகள்");
  await expect(message).toContainText("18 ஜனவரி 2027");
  const share = page.getByRole("link", { name: /Share on WhatsApp/ });
  await expect(share).toHaveAttribute("href", /^https:\/\/wa\.me\//); // opened by the lawyer only
  // Tapping Share is recorded: the case history then says the update went out.
  const [whatsapp] = await Promise.all([page.waitForEvent("popup"), share.click()]);
  await whatsapp.close();
  await expect(page.getByText(/WhatsApp opened with the message/)).toBeVisible();
  await page.goto("/cases");
  await page.getByLabel("Search cases").fill("412"); // its next date is in 2027 now
  // The file cover writes the parties on two pen lines; the link carries the case's name.
  await page
    .getByRole("link", { name: /Ramesh vs Suresh/ })
    .first()
    .click();
  await page.getByRole("tab", { name: /^Hearings/ }).click();
  await expect(page.getByText("Update shared with client")).toHaveCount(2); // seeded + this one

  await page.goto("/tasks");
  await expect(page.getByText(/rent receipts/i).first()).toBeVisible();
  await expect(page.getByText(/memo of appearance/i).first()).toBeVisible();
});

test("an ambiguous next date blocks saving until the lawyer fixes it", async ({ page }) => {
  await openDemo(page);
  await page.goto("/capture");
  await page.getByRole("button", { name: "Type instead" }).click();
  // 17 January 2027 is a Sunday: courts are closed, so the date is flagged, not trusted.
  await page
    .locator("textarea")
    .fill("Ramesh versus Suresh, posted to 17th January 2027. Respondent must file the counter.");
  await page.getByRole("button", { name: "Understand it" }).click();
  await expect(page.getByText("Check the entry")).toBeVisible();
  await expect(page.getByText(/Sunday/).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm and save" })).toBeDisabled();
});
