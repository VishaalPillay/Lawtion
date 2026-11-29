import { describe, expect, it } from "vitest";
import { buildClientMessage, type MessageFacts } from "./compose";
import { displayPhone, whatsappLink } from "./whatsapp";

const FACTS: MessageFacts = {
  clientName: "Ramesh Kumar",
  caseNumber: "O.S. No. 412 of 2025",
  outcome: "adjourned",
  nextDate: "2027-01-18",
  purpose: "Evidence",
  clientTasks: ["Bring the rent receipts"],
};

describe("client update", () => {
  it("drafts Tamil with the date in Tamil and an English gloss for the lawyer", () => {
    const m = buildClientMessage(FACTS, "ta");
    expect(m.body).toContain("வணக்கம் Ramesh Kumar,");
    expect(m.body).toContain("அடுத்த விசாரணை: திங்கள், 18 ஜனவரி, 2027. நோக்கம்: சாட்சியம்.");
    expect(m.gloss).toContain("Next hearing: Monday, 18 January 2027. Purpose: evidence.");
  });

  it("flags the lawyer's own words it cannot translate without a key, instead of guessing", () => {
    const m = buildClientMessage(FACTS, "ta");
    expect(m.body).toContain("• Bring the rent receipts");
    expect(m.flags).toEqual([expect.stringMatching(/^1 line stays in English/)]);
  });

  it("writes Hindi and plain English too", () => {
    expect(buildClientMessage(FACTS, "hi").body).toContain(
      "अगली सुनवाई: सोमवार, 18 जनवरी 2027। उद्देश्य: गवाही।",
    );
    const en = buildClientMessage(FACTS, "en");
    expect(en.gloss).toBeNull();
    expect(en.flags).toEqual([]);
    expect(en.body.split("\n")).toEqual([
      "Hello Ramesh Kumar,",
      "About your case O.S. No. 412 of 2025:",
      "Today's hearing was adjourned.",
      "Next hearing: Monday, 18 January 2027. Purpose: evidence.",
      "",
      "What you need to do:",
      "• Bring the rent receipts",
      "",
      "Your advocate",
    ]);
  });

  it("says only what was confirmed: no next date, no tasks, nothing invented", () => {
    const m = buildClientMessage(
      { ...FACTS, outcome: "disposed", nextDate: null, purpose: null, clientTasks: [] },
      "en",
    );
    expect(m.body).not.toMatch(/Next hearing|need to do/);
    expect(m.body).toContain("Your case was disposed of today.");
  });
});

describe("WhatsApp hand-off", () => {
  it("opens a chat with the client and the message ready, never sending it", () => {
    expect(whatsappLink("+919800000001", "Hi & bye")).toBe(
      "https://wa.me/919800000001?text=Hi%20%26%20bye",
    );
    expect(whatsappLink(null, "Hi")).toBe("https://wa.me/?text=Hi");
    expect(displayPhone("+919800000001")).toBe("+91 98000 00001");
  });
});
