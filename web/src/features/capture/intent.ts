import type {
  HearingDraft,
  InputLanguage,
  NewCaseDraft,
  PaymentDraft,
  UnderstandChoice,
  UnderstandResult,
} from "@/lib/api/client";
import type { SpeechLang } from "@/lib/audio/speech";
import type { CaptureState } from "./store";

/** The mic's language, as the server's input language: the mic offers exactly those five. */
export function inputLanguageOf(lang: SpeechLang): InputLanguage {
  return lang;
}

const NOT_UNDERSTOOD = "Couldn't work out what that was";

/**
 * Where the mic's result goes: the hearing card, the new-case or payment card, the spoken
 * answer, or "which did you mean?". A result missing the part its intent needs is an error,
 * never an empty card. `withHearing` lets the caller settle the case the lawyer tapped.
 */
export function stepFor(
  result: UnderstandResult,
  transcript: string,
  withHearing: (draft: HearingDraft) => HearingDraft = (d) => d,
): CaptureState {
  const missing: CaptureState = { step: "error", message: NOT_UNDERSTOOD, transcript };
  switch (result.intent) {
    case "hearing_update":
      return result.hearing ? { step: "review", draft: withHearing(result.hearing) } : missing;
    case "new_case":
      return result.new_case ? { step: "intake", draft: result.new_case } : missing;
    case "payment":
      return result.payment ? { step: "payment", draft: result.payment } : missing;
    case "case_edit":
      return result.case_edit ? { step: "edit", draft: result.case_edit } : missing;
    case "question":
      return result.answer
        ? { step: "answer", transcript, answer: result.answer, plan: result.question ?? null }
        : missing;
    case "unclear": {
      const choices = result.choices ?? [];
      return choices.length > 0 ? { step: "choose", transcript, choices } : missing;
    }
  }
}

/** The lawyer picked one of the "which did you mean?" buttons: open its card. */
export function stepForChoice(
  choice: UnderstandChoice,
  withHearing: (draft: HearingDraft) => HearingDraft = (d) => d,
): CaptureState {
  switch (choice.intent) {
    case "hearing_update":
      return { step: "review", draft: withHearing(choice.draft as HearingDraft) };
    case "new_case":
      return { step: "intake", draft: choice.draft as NewCaseDraft };
    case "payment":
      return { step: "payment", draft: choice.draft as PaymentDraft };
    default:
      // The contract only offers cards to choose between; anything else is a server bug.
      return { step: "error", message: NOT_UNDERSTOOD, transcript: choice.draft.transcript };
  }
}

const money = (digits: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
const WHOLE = money(0);
const WITH_PAISE = money(2);

/** Money crosses the API as integer paise; the lawyer reads Indian rupees: ₹1,50,000. */
export function rupees(paise: number): string {
  return (paise % 100 === 0 ? WHOLE : WITH_PAISE).format(paise / 100);
}
