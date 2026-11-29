import { longDate, type Outcome } from "@/features/confirm/draft";

/**
 * Client update, drafted ONLY from fields the lawyer confirmed (ARCHITECTURE §3, "client
 * message pipeline"). A preview stand-in for POST /api/hearings/{id}/message, which will use
 * workstream B's checked templates, Babel dates and Sarvam translation.
 * TODO(contract): call the API once it is in the OpenAPI schema; keep this as the offline fallback.
 *
 * No advice, no predictions: it says what happened, the next date, and what the client must do.
 * Free text it cannot translate without a key stays in English and is flagged.
 */

export type MessageLanguage = "ta" | "hi" | "en";

export const LANGUAGES: { value: MessageLanguage; label: string; name: string }[] = [
  { value: "ta", label: "தமிழ்", name: "Tamil" },
  { value: "hi", label: "हिंदी", name: "Hindi" },
  { value: "en", label: "English", name: "English" },
];

export interface MessageFacts {
  clientName: string;
  caseNumber: string;
  outcome: Outcome | null;
  /** The day of the hearing being reported (YYYY-MM-DD), as the lawyer confirmed it. */
  hearingDate: string;
  /** The device's own date (YYYY-MM-DD). The message says "today" only when they match. */
  today: string;
  nextDate: string | null;
  purpose: string | null;
  clientTasks: string[];
}

export interface ClientMessage {
  language: MessageLanguage;
  body: string;
  /** English reading of the body for the lawyer. Null when the message is already English. */
  gloss: string | null;
  flags: string[];
  source: "template";
}

interface Template {
  hello: (name: string) => string;
  about: (caseNumber: string) => string;
  /** `on` is the hearing date written out, or null when the hearing was today. */
  outcome: Record<Outcome, (on: string | null) => string>;
  next: (date: string, purpose: string | null) => string;
  tasks: string;
  signoff: string;
  purposes: Record<string, string>;
  date: (iso: string) => string;
}

const intlDate = (locale: string) => (iso: string) =>
  new Intl.DateTimeFormat(locale, {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date(`${iso}T00:00:00`));

const TEMPLATES: Record<MessageLanguage, Template> = {
  ta: {
    hello: (name) => (name ? `வணக்கம் ${name},` : "வணக்கம்,"),
    about: (no) => `உங்கள் வழக்கு ${no} பற்றி:`,
    outcome: {
      adjourned: (on) =>
        on ? `${on} அன்று நடந்த விசாரணை ஒத்திவைக்கப்பட்டது.` : "இன்றைய விசாரணை ஒத்திவைக்கப்பட்டது.",
      heard: (on) => `${on ? `${on} அன்று` : "இன்று"} உங்கள் வழக்கு விசாரிக்கப்பட்டது.`,
      order_reserved: () => "நீதிமன்றம் தனது உத்தரவை பின்னர் வழங்கும்.",
      disposed: (on) =>
        `உங்கள் வழக்கு ${on ? `${on} அன்று` : "இன்று"} முடித்து வைக்கப்பட்டது. விவரங்களுக்கு என்னை அழைக்கவும்.`,
    },
    next: (date, purpose) => `அடுத்த விசாரணை: ${date}.${purpose ? ` நோக்கம்: ${purpose}.` : ""}`,
    tasks: "நீங்கள் செய்ய வேண்டியது:",
    signoff: "உங்கள் வழக்கறிஞர்",
    purposes: {
      evidence: "சாட்சியம்",
      arguments: "வாதம்",
      counter: "பதில் மனு",
      "cross-examination": "குறுக்கு விசாரணை",
      orders: "உத்தரவு",
      judgment: "தீர்ப்பு",
      hearing: "விசாரணை",
    },
    date: intlDate("ta-IN"),
  },
  hi: {
    hello: (name) => (name ? `नमस्ते ${name} जी,` : "नमस्ते,"),
    about: (no) => `आपके मुकदमे ${no} के बारे में:`,
    outcome: {
      adjourned: (on) => `${on ? `${on} की` : "आज की"} सुनवाई स्थगित हो गई।`,
      heard: (on) => `${on ? `${on} को` : "आज"} आपके मुकदमे की सुनवाई हुई।`,
      order_reserved: () => "अदालत अपना आदेश बाद में देगी।",
      disposed: (on) =>
        `आपका मुकदमा ${on ? `${on} को` : "आज"} निपटा दिया गया। पूरी जानकारी के लिए मुझे फ़ोन करें।`,
    },
    next: (date, purpose) => `अगली सुनवाई: ${date}।${purpose ? ` उद्देश्य: ${purpose}।` : ""}`,
    tasks: "आपको यह करना है:",
    signoff: "आपके वकील",
    purposes: {
      evidence: "गवाही",
      arguments: "बहस",
      counter: "जवाब",
      "cross-examination": "जिरह",
      orders: "आदेश",
      judgment: "फ़ैसला",
      hearing: "सुनवाई",
    },
    date: intlDate("hi-IN"),
  },
  en: {
    hello: (name) => (name ? `Hello ${name},` : "Hello,"),
    about: (no) => `About your case ${no}:`,
    outcome: {
      adjourned: (on) =>
        on ? `The hearing on ${on} was adjourned.` : "Today's hearing was adjourned.",
      heard: (on) => `Your case was heard ${on ? `on ${on}` : "today"}.`,
      order_reserved: () => "The court will give its order later.",
      disposed: (on) =>
        `Your case was disposed of ${on ? `on ${on}` : "today"}. Please call me for the details.`,
    },
    next: (date, purpose) =>
      `Next hearing: ${date}.${purpose ? ` Purpose: ${purpose.toLowerCase()}.` : ""}`,
    tasks: "What you need to do:",
    signoff: "Your advocate",
    purposes: {},
    date: longDate,
  },
};

function render(lang: MessageLanguage, f: MessageFacts): { text: string; untranslated: string[] } {
  const t = TEMPLATES[lang];
  const untranslated: string[] = [];
  let purpose: string | null = null;
  if (f.purpose) {
    const known = t.purposes[f.purpose.trim().toLowerCase()];
    if (lang === "en") purpose = f.purpose;
    else if (known) purpose = known;
    else {
      purpose = f.purpose;
      untranslated.push(f.purpose);
    }
  }
  const lines = [t.hello(f.clientName), t.about(f.caseNumber)];
  // The lawyer may record a hearing from an earlier day: then name the day, never "today".
  const on = f.hearingDate === f.today ? null : t.date(f.hearingDate);
  if (f.outcome) lines.push(t.outcome[f.outcome](on));
  if (f.nextDate) lines.push(t.next(t.date(f.nextDate), purpose));
  if (f.clientTasks.length > 0) {
    lines.push("", t.tasks, ...f.clientTasks.map((task) => `• ${task}`));
    if (lang !== "en") untranslated.push(...f.clientTasks);
  }
  lines.push("", t.signoff);
  return { text: lines.join("\n"), untranslated };
}

export function buildClientMessage(facts: MessageFacts, language: MessageLanguage): ClientMessage {
  const { text, untranslated } = render(language, facts);
  const name = LANGUAGES.find((l) => l.value === language)?.name ?? language;
  const flags =
    untranslated.length > 0
      ? [
          `${untranslated.length === 1 ? "1 line stays" : `${untranslated.length} lines stay`} in English. Translating your own words into ${name} needs a Sarvam key, so check it or edit it yourself.`,
        ]
      : [];
  return {
    language,
    body: text,
    gloss: language === "en" ? null : render("en", facts).text,
    flags,
    source: "template",
  };
}
