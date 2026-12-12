import { describe, expect, it } from "vitest";
import { SAMPLE_DRAFT } from "@/features/confirm/sampleDraft";
import type { NewCaseDraft, PaymentDraft, UnderstandResult } from "@/lib/api/client";
import { inputLanguageOf, rupees, stepFor, stepForChoice } from "./intent";

const base: UnderstandResult = {
  intent: "unclear",
  confidence: 0.5,
  source: "rules",
  ai_pending: false,
};
const intake: NewCaseDraft = { transcript: "New case, Murugan against Selvam" } as NewCaseDraft;
const paid: PaymentDraft = { transcript: "Murugan paid 2,000" } as PaymentDraft;

describe("inputLanguageOf", () => {
  it("sends the mic's language as the input language", () => {
    expect(inputLanguageOf("ta_en")).toBe("ta_en");
    expect(inputLanguageOf("hi_en")).toBe("hi_en");
    expect(inputLanguageOf("ta")).toBe("ta");
    expect(inputLanguageOf("en")).toBe("en");
  });
});

describe("stepFor", () => {
  it("sends a hearing update to the confirm card, through the case check", () => {
    const step = stepFor(
      { ...base, intent: "hearing_update", hearing: SAMPLE_DRAFT },
      "x",
      (d) => ({
        ...d,
        transcript: "checked",
      }),
    );
    expect(step).toMatchObject({ step: "review", draft: { transcript: "checked" } });
  });

  it("opens the new-case and payment cards", () => {
    expect(stepFor({ ...base, intent: "new_case", new_case: intake }, "x").step).toBe("intake");
    expect(stepFor({ ...base, intent: "payment", payment: paid }, "x").step).toBe("payment");
  });

  it("answers a question with the server's words", () => {
    const answer = { answer_text: "Nothing is listed.", items: [], speech_lang: "en" as const };
    expect(stepFor({ ...base, intent: "question", answer }, "what tomorrow")).toEqual({
      step: "answer",
      transcript: "what tomorrow",
      answer,
      plan: null,
    });
  });

  it("asks which one when unclear", () => {
    const choices = [{ intent: "payment" as const, label: "A payment", draft: paid }];
    expect(stepFor({ ...base, choices }, "x")).toEqual({
      step: "choose",
      transcript: "x",
      choices,
    });
  });

  it("never shows an empty card: a result missing its part is an error", () => {
    expect(stepFor({ ...base, intent: "hearing_update" }, "words")).toEqual({
      step: "error",
      message: "Couldn't work out what that was",
      transcript: "words",
    });
    expect(stepFor(base, "words").step).toBe("error"); // unclear with no choices
  });
});

describe("stepForChoice", () => {
  it("opens the picked card", () => {
    expect(stepForChoice({ intent: "new_case", label: "New case", draft: intake })).toEqual({
      step: "intake",
      draft: intake,
    });
    expect(
      stepForChoice({ intent: "hearing_update", label: "Update", draft: SAMPLE_DRAFT }).step,
    ).toBe("review");
  });
});

describe("rupees", () => {
  it("reads paise as Indian rupees", () => {
    expect(rupees(1_500_000)).toBe("₹15,000");
    expect(rupees(15_000_000)).toBe("₹1,50,000");
    expect(rupees(150)).toBe("₹1.50");
  });
});
