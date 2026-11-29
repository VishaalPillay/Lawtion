import { describe, expect, it } from "vitest";
import { buildClientMessage, type MessageFacts } from "./compose";
import { displayPhone, whatsappLink } from "./whatsapp";

const FACTS: MessageFacts = {
  clientName: "Ramesh Kumar",
  caseNumber: "O.S. No. 412 of 2025",
  outcome: "adjourned",
  hearingDate: "2026-11-30",
  today: "2026-11-30",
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

describe("a hearing recorded on a later day", () => {
  const LATE = { ...FACTS, hearingDate: "2026-11-27", today: "2026-11-30" };

  it("names the hearing's own day instead of saying today", () => {
    const en = buildClientMessage(LATE, "en");
    expect(en.body).toContain("The hearing on Friday, 27 November 2026 was adjourned.");
    expect(en.body).not.toMatch(/today/i);
    expect(
      buildClientMessage({ ...LATE, outcome: "disposed", nextDate: null }, "en").body,
    ).toContain("Your case was disposed of on Friday, 27 November 2026.");
    expect(buildClientMessage({ ...LATE, outcome: "heard" }, "en").body).toContain(
      "Your case was heard on Friday, 27 November 2026.",
    );
  });

  it("does the same in Tamil and Hindi, with the gloss to match", () => {
    const ta = buildClientMessage(LATE, "ta");
    expect(ta.body).toContain("வெள்ளி, 27 நவம்பர், 2026 அன்று நடந்த விசாரணை ஒத்திவைக்கப்பட்டது.");
    expect(ta.body).not.toContain("இன்று");
    expect(ta.gloss).toContain("The hearing on Friday, 27 November 2026 was adjourned.");
    const hi = buildClientMessage(LATE, "hi");
    expect(hi.body).toContain("शुक्रवार, 27 नवंबर 2026 की सुनवाई स्थगित हो गई।");
    expect(hi.body).not.toContain("आज");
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
