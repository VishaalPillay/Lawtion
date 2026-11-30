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

/** A 0-length WAV: played inside the tap so iOS lets the same element play the voice later. */
const SILENT_WAV =
  "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=";

/** One line spoken by the server's voice (POST /api/speech): a WAV, or an error. */
export async function fetchSpokenLine(text: string): Promise<Blob> {
  const res = await withSession(() =>
    api.POST("/api/speech", { body: { text, language: "en" }, parseAs: "blob" }),
  );
  if (!res.response.ok || !(res.data instanceof Blob)) throw new Error("No voice");
  return res.data;
}

/**
 * Read the lines with the server's natural voice (Groq), one clip per line so the board can
 * highlight what is being read. The next line is fetched while one plays. If the voice
 * fails at any point, the rest is read with the phone's own voice: reading never just stops.
 * Must start from a tap (iOS). Returns a function that stops reading.
 */
export function readAloudVoiced(
  lines: SpokenLine[],
  events: { onLine: (key: string) => void; onEnd: () => void },
  speak: (text: string) => Promise<Blob> = fetchSpokenLine,
): () => void {
  const audio = new Audio();
  audio.src = SILENT_WAV;
  audio.play().catch(() => {}); // unlock playback inside the tap
  let stopped = false;
  let fallback: (() => void) | null = null;

  const play = (blob: Blob) =>
    new Promise<void>((resolve, reject) => {
      const url = URL.createObjectURL(blob);
      audio.onended = () => {
        URL.revokeObjectURL(url);
        resolve();
      };
      audio.onerror = () => {
        URL.revokeObjectURL(url);
        reject(new Error("playback failed"));
      };
      audio.src = url;
      audio.play().catch(reject);
    });

  void (async () => {
    let next = lines[0] ? speak(lines[0].text) : null;
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (!line || stopped || !next) return;
      const current = next;
      next = lines[i + 1] ? speak(lines[i + 1]?.text ?? "") : null;
      next?.catch(() => {}); // a failed prefetch is handled when its turn comes
      try {
        const blob = await current;
        if (stopped) return;
        events.onLine(line.key);
        await play(blob);
      } catch {
        if (stopped) return;
        fallback = readAloud(lines.slice(i), events); // the phone's voice takes over
        return;
      }
    }
    if (!stopped) events.onEnd();
  })();

  return () => {
    stopped = true;
    audio.pause();
    fallback?.();
  };
}
