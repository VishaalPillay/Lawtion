import { Link } from "@tanstack/react-router";
import { ChevronRight, Mic, Volume2, VolumeX } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Stamp } from "@/components/law/Stamp";
import { PrimaryButton, SecondaryButton } from "@/components/ui/PillButton";
import { canReadAloud, readAloud, readAloudVoiced, speakable } from "@/features/briefing/briefing";
import { longDate } from "@/features/confirm/draft";
import type { Answer, QuestionPlan } from "@/lib/api/client";
import { rupees } from "./intent";
import { HeardWords, ResultHeader } from "./ResultHeader";

/**
 * A question to the diary ("What do I have tomorrow?"): the server's answer, built only from
 * the lawyer's own rows, shown and read aloud. Nothing here writes. A request for advice gets
 * the server's refusal, marked as such.
 */
export function AnswerView({
  transcript,
  answer,
  plan,
  serverVoice = false,
  onAskAgain,
  onEditWords,
  onClose,
}: {
  transcript: string;
  answer: Answer;
  plan: QuestionPlan | null;
  /** The server can read aloud (Groq); else the phone's own voice. */
  serverVoice?: boolean;
  onAskAgain: () => void;
  onEditWords: () => void;
  onClose: () => void;
}) {
  const [reading, setReading] = useState(false);
  const stop = useRef<(() => void) | null>(null);
  // The server's voice falls back to the phone's mid-answer, so the phone's must exist.
  const voice = canReadAloud();

  const read = () => {
    stop.current?.();
    const lines = [{ key: "answer", text: speakable(answer.answer_text) }];
    const events = { onLine: () => setReading(true), onEnd: () => setReading(false) };
    setReading(true);
    stop.current = serverVoice ? readAloudVoiced(lines, events) : readAloud(lines, events);
  };
  const quiet = () => {
    stop.current?.();
    stop.current = null;
    setReading(false);
  };

  // Spoken as soon as it arrives: the mic tap was the gesture. If the phone refuses (iOS can),
  // the button below starts it.
  // biome-ignore lint/correctness/useExhaustiveDependencies: once per answer.
  useEffect(() => {
    if (voice) read();
    return () => stop.current?.();
  }, [answer]);

  const refused = plan?.query_type === "advice";

  return (
    <main className="mx-auto flex min-h-svh max-w-md flex-col px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+24px)]">
      <ResultHeader
        title="From your diary"
        lead="Answered only from what your diary holds."
        onEditWords={onEditWords}
        onClose={onClose}
        aside={
          refused ? (
            <Stamp tilt={6} className="mt-2">
              Diary only
            </Stamp>
          ) : undefined
        }
      />
      <HeardWords transcript={transcript} />

      <section aria-label="Answer" aria-live="polite" className="mt-6">
        <p className="text-[24px] leading-[1.3] font-medium">{answer.answer_text}</p>
      </section>

      {(answer.items ?? []).length > 0 && (
        <ul className="mt-5">
          {(answer.items ?? []).map((item) => {
            const meta = [
              item.on_date && longDate(item.on_date),
              item.detail,
              item.amount_paise != null && rupees(item.amount_paise),
            ].filter(Boolean);
            const body = (
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="text-lg font-medium">{item.title}</span>
                {meta.length > 0 && (
                  <span className="text-[15px] leading-[1.45] font-medium text-ink-dim">
                    {meta.join(" · ")}
                  </span>
                )}
              </span>
            );
            return (
              <li
                key={`${item.case_id ?? item.title}-${item.on_date ?? ""}`}
                className="border-t border-line"
              >
                {item.case_id ? (
                  <Link
                    to="/cases/$caseId"
                    params={{ caseId: item.case_id }}
                    className="flex min-h-16 items-center gap-3 py-3"
                  >
                    {body}
                    <ChevronRight aria-hidden="true" className="size-5 shrink-0 text-ink-dim" />
                  </Link>
                ) : (
                  <div className="flex min-h-16 items-center py-3">{body}</div>
                )}
              </li>
            );
          })}
        </ul>
      )}

      <div className="mt-auto flex flex-col gap-3 pt-6">
        {voice && (
          <SecondaryButton onClick={reading ? quiet : read} className="gap-2">
            {reading ? (
              <VolumeX aria-hidden="true" className="size-5" />
            ) : (
              <Volume2 aria-hidden="true" className="size-5" />
            )}
            {reading ? "Stop reading" : "Read it aloud"}
          </SecondaryButton>
        )}
        <PrimaryButton onClick={onAskAgain}>
          <span className="flex items-center gap-2">
            <Mic aria-hidden="true" className="size-5" />
            Ask something else
          </span>
        </PrimaryButton>
      </div>
    </main>
  );
}
