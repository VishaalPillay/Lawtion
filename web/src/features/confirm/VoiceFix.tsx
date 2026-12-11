import { CircleAlert, Keyboard, Mic, PenLine, Square, Undo2 } from "lucide-react";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import { Scribble } from "@/components/law/Scribble";
import { Stamp } from "@/components/law/Stamp";
import {
  type Engine,
  type Listening,
  type SpeechErrorKind,
  savedSpeechLang,
  startListening,
} from "@/lib/audio/speech";
import { cn } from "@/lib/utils";

const ERRORS: Record<SpeechErrorKind, string> = {
  permission:
    "LAWTION can't use the microphone. Allow it in your browser settings, or type the fix.",
  network: "Lost the connection while listening. Try again, or type the fix.",
  "no-speech": "Didn't catch anything. Tap the mic and say the fix, or type it.",
  other: "Voice isn't working here right now. Type the fix instead.",
};

/** What came back from the last correction, for the slip to say. */
export type FixReply =
  /** `by: "check"`: the AI check changed it, not the lawyer's words. */
  | { kind: "amended"; what: string[]; by?: "check" }
  | { kind: "undone" }
  | { kind: "unclear"; message: string }
  | { kind: "failed"; message: string };

type Mode =
  | { kind: "idle" }
  | { kind: "listening"; partial: string }
  | { kind: "typing"; text: string }
  | { kind: "error"; error: SpeechErrorKind };

interface VoiceFixProps {
  engine: Engine;
  /** The words being applied right now, while POST /api/drafts/correct is out. */
  applying: string | null;
  reply: FixReply | null;
  onSaid: (utterance: string) => void;
  /** Called when the lawyer starts a new fix, so the old reply can go. */
  onStart: () => void;
  /** Put the card back as it was before the last fix. Absent when there is nothing to undo. */
  onUndo?: () => void;
  /** The primary action ("Confirm and save"), laid out beside the mic. */
  children: ReactNode;
}

/** Fixes the correction grammar understands with no AI key (checked on the Docker stack). */
export const FIX_EXAMPLES = [
  "No, next date is Monday",
  "Make it heard",
  "Purpose is arguments",
  "Client has to bring the sale deed",
  "Remove the rent receipts task",
];

function Examples() {
  return (
    <p className="mt-2 text-[15px] leading-[1.45] text-ink-dim">
      Try: {FIX_EXAMPLES.map((e) => `“${e}”`).join(" · ")}
    </p>
  );
}

const sentence = (what: string[], by?: "check") => {
  const list =
    what.length > 1 ? `${what.slice(0, -1).join(", ")} and ${what[what.length - 1]}` : what[0];
  if (by === "check") {
    return `A second look at your words changed the ${list}, marked on the card. Check it, then confirm.`;
  }
  return `${list?.[0]?.toUpperCase()}${list?.slice(1)} changed and marked on the card. Check it, then confirm.`;
};

/**
 * Correct the confirm card by voice: "no, next date is Monday", "add a task for the client:
 * bring the sale deed". Same capture as the main mic (our stream with a key, the phone's own
 * recognizer without one) and typing is always one tap away. The words go to the server's
 * correction grammar; the card applies only what changed. It never saves anything.
 */
export function VoiceFix({
  engine,
  applying,
  reply,
  onSaid,
  onStart,
  onUndo,
  children,
}: VoiceFixProps) {
  const [mode, setMode] = useState<Mode>({ kind: "idle" });
  const session = useRef<Listening | null>(null);
  const inputId = useId();
  const canListen = engine !== "none";
  const busy = applying !== null;

  useEffect(() => () => session.current?.cancel(), []);

  const type = (text = "") => {
    session.current?.cancel();
    session.current = null;
    onStart();
    setMode({ kind: "typing", text });
  };

  const begin = () => {
    // Inside the tap: iOS only starts the mic and recognition from a user gesture.
    if (engine === "none") return type();
    onStart();
    setMode({ kind: "listening", partial: "" });
    session.current = startListening(engine, savedSpeechLang(), {
      onPartial: (partial) => setMode({ kind: "listening", partial }),
      onLevel: () => {},
      onEnd: ({ transcript }) => {
        session.current = null;
        setMode({ kind: "idle" });
        if (transcript.trim()) onSaid(transcript.trim());
      },
      onError: (error) => {
        session.current = null;
        setMode({ kind: "error", error });
      },
    });
  };

  const tapMic = () => {
    if (busy) return;
    if (mode.kind === "listening") session.current?.stop();
    else begin();
  };

  const submitTyped = () => {
    if (mode.kind !== "typing" || !mode.text.trim()) return;
    const text = mode.text.trim();
    setMode({ kind: "idle" });
    onSaid(text);
  };

  const listening = mode.kind === "listening";
  const showSlip = mode.kind !== "idle" || busy || reply !== null;

  return (
    <>
      {showSlip && (
        <section
          aria-label="Correction"
          aria-live="polite"
          className="relative rounded-[20px] bg-paper px-5 pt-4 pb-3 shadow-[0_1px_0_var(--color-line)]"
        >
          {mode.kind === "listening" && (
            <>
              <Scribble tilt={-4} className="text-[20px]">
                Objection noted…
              </Scribble>
              <p className="mt-1.5 min-h-7 text-[19px] leading-[1.4]">
                {mode.partial || <span className="text-ink-dim">Say what to change…</span>}
              </p>
              {!mode.partial && <Examples />}
              <div className="mt-1 flex items-center justify-between gap-3">
                <span className="text-[15px] font-medium text-ink-dim">Stops when you pause</span>
                <TypeLink onClick={() => type(mode.partial)} />
              </div>
            </>
          )}

          {mode.kind === "typing" && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                submitTyped();
              }}
              className="flex flex-col gap-2"
            >
              <label htmlFor={inputId} className="text-[15px] font-medium text-ink-dim">
                Type the fix
              </label>
              <div className="flex gap-2">
                <input
                  id={inputId}
                  // biome-ignore lint/a11y/noAutofocus: the lawyer just asked to type.
                  autoFocus
                  value={mode.text}
                  onChange={(e) => setMode({ kind: "typing", text: e.target.value })}
                  placeholder={FIX_EXAMPLES[0]}
                  enterKeyHint="done"
                  className="h-12 min-w-0 flex-1 rounded-full bg-surface px-4 text-[17px] text-ink outline-none placeholder:text-ink-dim focus:ring-2 focus:ring-ink"
                />
                <button
                  type="submit"
                  disabled={!mode.text.trim()}
                  className="h-12 shrink-0 rounded-full bg-accent px-5 text-[17px] font-medium text-on-accent disabled:opacity-50"
                >
                  Apply
                </button>
              </div>
              <Examples />
            </form>
          )}

          {mode.kind === "error" && (
            <div className="flex flex-col gap-1">
              <p role="alert" className="flex gap-2 text-[15px] leading-[1.45] font-medium">
                <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-danger" />
                {ERRORS[mode.error]}
              </p>
              <div className="flex justify-end">
                <TypeLink onClick={() => type()} />
              </div>
            </div>
          )}

          {mode.kind === "idle" && busy && (
            <p className="text-[17px] leading-[1.45]">
              <span className="text-ink-dim">Amending… </span>“{applying}”
            </p>
          )}

          {mode.kind === "idle" && !busy && reply?.kind === "amended" && (
            <div className="flex flex-col">
              <div className="flex items-start gap-3">
                <Stamp size="sm" tilt={-6} className="mt-0.5">
                  Amended
                </Stamp>
                <p className="text-[15px] leading-[1.45] font-medium">
                  {sentence(reply.what, reply.by)}
                </p>
              </div>
              {onUndo && (
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={onUndo}
                    className="-mr-2 flex min-h-12 items-center gap-1.5 px-2 text-[15px] font-medium underline underline-offset-4"
                  >
                    <Undo2 aria-hidden="true" className="size-4" />
                    Undo
                  </button>
                </div>
              )}
            </div>
          )}

          {mode.kind === "idle" && !busy && reply?.kind === "undone" && (
            <p className="text-[15px] leading-[1.45] font-medium">
              Undone. The card is back as it was before that fix.
            </p>
          )}

          {mode.kind === "idle" &&
            !busy &&
            (reply?.kind === "unclear" || reply?.kind === "failed") && (
              <div className="flex flex-col gap-1">
                <p role="alert" className="flex gap-2 text-[15px] leading-[1.45] font-medium">
                  <CircleAlert
                    aria-hidden="true"
                    className={cn(
                      "mt-0.5 size-4 shrink-0",
                      reply.kind === "failed" ? "text-danger" : "text-caution",
                    )}
                  />
                  {reply.message} Nothing on the card changed.
                </p>
                <div className="flex justify-end">
                  <TypeLink onClick={() => type()} />
                </div>
              </div>
            )}
        </section>
      )}

      <div className="flex items-center gap-2.5">
        <button
          type="button"
          onClick={tapMic}
          disabled={busy}
          aria-pressed={canListen ? listening : undefined}
          aria-label={
            !canListen
              ? "Type a correction"
              : listening
                ? "Stop and apply the fix"
                : "Correct by voice"
          }
          className={cn(
            "flex size-13 shrink-0 items-center justify-center rounded-full border-[1.5px] transition-transform duration-300 ease-spring active:scale-96 disabled:opacity-50",
            listening ? "border-capsule bg-capsule text-on-capsule" : "border-ink text-ink",
          )}
        >
          {!canListen ? (
            <PenLine aria-hidden="true" className="size-5" />
          ) : listening ? (
            <Square aria-hidden="true" className="size-4 fill-current" />
          ) : (
            <Mic aria-hidden="true" className="size-5" />
          )}
        </button>
        <div className="min-w-0 flex-1">{children}</div>
      </div>
    </>
  );
}

function TypeLink({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="-mr-2 flex min-h-12 items-center gap-1.5 px-2 text-[15px] font-medium underline underline-offset-4"
    >
      <Keyboard aria-hidden="true" className="size-4" />
      Type it
    </button>
  );
}
