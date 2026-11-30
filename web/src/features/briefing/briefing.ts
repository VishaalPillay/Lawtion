import { useQuery } from "@tanstack/react-query";
import { addDays, format, isWeekend, parseISO, startOfDay } from "date-fns";
import { api, type Schemas } from "@/lib/api/client";
import { ok, withSession } from "@/lib/api/session";

export type Briefing = Schemas["Briefing"];
export type BriefingHall = Schemas["BriefingHall"];
export type BriefingItem = Schemas["BriefingItem"];

const FULL = "EEEE, d MMMM yyyy";
export const isoDay = (d: Date) => format(d, "yyyy-MM-dd");

/** The next day court sits after `now`: tomorrow, or Monday from a Friday or the weekend. */
export function nextCourtDay(now: Date): Date {
  let d = addDays(startOfDay(now), 1);
  while (isWeekend(d)) d = addDays(d, 1);
  return d;
}

/** What is listed on a day, grouped by court hall: GET /api/briefing?date=. Read-only. */
export function useBriefing(day: string) {
  return useQuery({
    queryKey: ["briefing", day],
    queryFn: async () =>
      ok(
        await withSession(() => api.GET("/api/briefing", { params: { query: { date: day } } })),
        "load the briefing",
      ),
    staleTime: 30_000,
  });
}

/** One sentence the phone reads aloud; `key` ties it to the row it is about, if any. */
export interface SpokenLine {
  key: string;
  text: string;
}

const plural = (n: number, one: string, many: string) => (n === 1 ? `one ${one}` : `${n} ${many}`);
const sentence = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** Case titles and numbers the way a person says them: "versus", "number 412 of 2025". */
export function speakable(text: string): string {
  return text
    .replace(/\bvs\.?\s/gi, "versus ")
    .replace(/\bv\.\s/g, "versus ")
    .replace(/\bNo\.\s*/g, "number ");
}

export const rowKey = (item: BriefingItem) => `case-${item.case_id}`;

/**
 * The briefing as sentences, built only from what the diary holds: the date in full, then
 * each hall and its hearings. No advice and no guesses: a missing purpose or client is
 * simply not mentioned.
 */
export function briefingScript(b: Briefing): SpokenLine[] {
  const date = format(parseISO(b.for_date), FULL);
  if (b.total === 0) return [{ key: "intro", text: `${date}. Nothing is listed.` }];
  const lines: SpokenLine[] = [
    {
      key: "intro",
      text: `${date}. ${sentence(plural(b.total, "hearing", "hearings"))}, in ${plural(b.halls.length, "hall", "halls")}.`,
    },
  ];
  for (const hall of b.halls) {
    const where = [hall.court_hall ?? "No hall on record", hall.court_name].filter(Boolean);
    lines.push({ key: `hall-${where.join("-")}`, text: `In ${where.join(", ")}.` });
    for (const item of hall.hearings) {
      const parts = [
        `${speakable(item.title)}${item.case_number ? `, ${speakable(item.case_number)}` : ""}${item.purpose ? `, for ${item.purpose.toLowerCase()}` : ""}.`,
      ];
      if (item.client_name) parts.push(`Client: ${item.client_name}.`);
      if (item.open_task_count > 0)
        parts.push(`${sentence(plural(item.open_task_count, "open task", "open tasks"))}.`);
      lines.push({ key: rowKey(item), text: parts.join(" ") });
    }
  }
  lines.push({ key: "outro", text: "That's the board." });
  return lines;
}

/** Whether this browser can read aloud (the Web Speech synthesis API). */
export const canReadAloud = () => typeof window !== "undefined" && "speechSynthesis" in window;

/**
 * Read the lines aloud with the phone's own voice, Indian English where the phone has one.
 * Must start from a tap: iOS only speaks inside a user gesture, so every line is queued here.
 * Returns a function that stops reading.
 */
export function readAloud(
  lines: SpokenLine[],
  events: { onLine: (key: string) => void; onEnd: () => void },
): () => void {
  const synth = window.speechSynthesis;
  synth.cancel();
  const voice =
    synth.getVoices().find((v) => v.lang === "en-IN") ??
    synth.getVoices().find((v) => v.lang.startsWith("en"));
  let stopped = false;
  lines.forEach((line, i) => {
    const u = new SpeechSynthesisUtterance(line.text);
    u.lang = "en-IN";
    if (voice) u.voice = voice;
    u.rate = 0.98;
    u.onstart = () => !stopped && events.onLine(line.key);
    if (i === lines.length - 1) {
      u.onend = () => !stopped && events.onEnd();
      u.onerror = () => !stopped && events.onEnd();
    }
    synth.speak(u);
  });
  return () => {
    stopped = true;
    synth.cancel();
  };
}
