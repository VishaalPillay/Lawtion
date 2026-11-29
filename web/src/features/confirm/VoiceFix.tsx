import { Mic } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { PrimaryButton, SecondaryButton } from "@/components/ui/PillButton";
import { savedLang } from "@/features/capture/VoiceCapture";
import {
  type Engine,
  type Listening,
  type SpeechErrorKind,
  startListening,
} from "@/lib/audio/speech";

const HEARD_ERRORS: Record<SpeechErrorKind, string> = {
  permission: "LAWTION can't use the microphone here. Type the fix instead.",
  network: "Lost the connection while listening. Try again, or type the fix.",
  "no-speech": "Didn't catch anything. Tap Speak again, or type the fix.",
  other: "Voice isn't working here right now. Type the fix instead.",
};

/**
 * Listening for one spoken fix on the confirm card. `start` must run inside the tap (iOS only
 * opens the mic from a user gesture), so the card calls it from its own button.
 */
export function useVoiceFix(engine: Engine, onHeard: (text: string) => void) {
  const [listening, setListening] = useState(false);
  const [partial, setPartial] = useState("");
  const [error, setError] = useState<string | null>(null);
  const session = useRef<Listening | null>(null);
  const heard = useRef(onHeard);
  heard.current = onHeard;

  useEffect(() => () => session.current?.cancel(), []);

  const start = () => {
    if (engine === "none") return;
    session.current?.cancel();
    setError(null);
    setPartial("");
    setListening(true);
    session.current = startListening(engine, savedLang(), {
      onPartial: setPartial,
      onLevel: () => {},
      onEnd: ({ transcript }) => {
        session.current = null;
        setListening(false);
        setPartial(transcript);
        if (transcript.trim()) heard.current(transcript);
      },
      onError: (kind) => {
        session.current = null;
        setListening(false);
        setError(HEARD_ERRORS[kind]);
      },
    });
  };
  const stop = () => session.current?.stop();
  const cancel = () => {
    session.current?.cancel();
    session.current = null;
    setListening(false);
  };
  return { canListen: engine !== "none", listening, partial, error, start, stop, cancel };
}

const EXAMPLES = [
  "Change the date to 15 January",
  "Make it heard",
  "Client has to bring the sale deed",
  "Remove the rent receipts task",
];

/**
 * The sheet body: the words as they come, then the fix in a text field the lawyer can edit
 * and send again. Typing works the same way when there is no voice.
 */
export function VoiceFixPanel({
  voice,
  text,
  onText,
  onApply,
  working,
  problem,
}: {
  voice: ReturnType<typeof useVoiceFix>;
  text: string;
  onText: (t: string) => void;
  onApply: (utterance: string) => void;
  working: boolean;
  problem: string | null;
}) {
  const fieldId = useId();
  const message = problem ?? voice.error;
  return (
    <div className="flex flex-col gap-4">
      {voice.listening ? (
        <div aria-live="polite" className="rounded-[24px] bg-ground px-5 py-4">
          <p className="flex items-center gap-2 text-[13px] font-semibold tracking-[0.04em] text-capsule">
            <span className="size-2 animate-pulse rounded-full bg-capsule" aria-hidden="true" />
            LISTENING
          </p>
          <p className="mt-1.5 min-h-[2.9em] text-[19px] leading-[1.45]">
            {voice.partial || "Say what to change."}
          </p>
        </div>
      ) : (
        <>
          <label htmlFor={fieldId} className="text-[15px] font-medium text-ink-dim">
            {voice.canListen ? "What you said (edit it if it's off)" : "Type the fix"}
          </label>
          <textarea
            id={fieldId}
            rows={2}
            value={text}
            disabled={working}
            onChange={(e) => onText(e.target.value)}
            placeholder={EXAMPLES[0]}
            className="-mt-2 w-full resize-none rounded-[20px] bg-ground p-4 text-[17px] leading-[1.45] text-ink outline-none placeholder:text-ink-dim focus:ring-2 focus:ring-ink"
          />
        </>
      )}

      {message && (
        <p role="alert" className="text-[15px] leading-[1.45] font-medium text-danger">
          {message}
        </p>
      )}

      <p className="text-[13px] leading-[1.5] font-medium text-ink-dim">
        Try: {EXAMPLES.map((e) => `“${e}”`).join(" · ")}
      </p>

      {voice.listening ? (
        <SecondaryButton onClick={voice.stop}>Done speaking</SecondaryButton>
      ) : (
        <div className="flex flex-col gap-2.5">
          <PrimaryButton disabled={working || !text.trim()} onClick={() => onApply(text)}>
            {working ? "Making the change…" : "Make the change"}
          </PrimaryButton>
          {voice.canListen && (
            <SecondaryButton disabled={working} onClick={voice.start} className="gap-2">
              <Mic aria-hidden="true" className="size-[18px]" />
              Speak again
            </SecondaryButton>
          )}
        </div>
      )}
    </div>
  );
}
