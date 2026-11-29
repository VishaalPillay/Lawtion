import { useNavigate, useSearch } from "@tanstack/react-router";
import { Mic, X } from "lucide-react";
import { useId, useState } from "react";
import { FrostedPill, PrimaryButton } from "@/components/ui/PillButton";
import { useCaptureStore } from "@/features/capture/store";
import { VoiceCapture } from "@/features/capture/VoiceCapture";
import { ConfirmCard, type ConfirmedHearing } from "@/features/confirm/ConfirmCard";
import { withChosenCase } from "@/features/confirm/draft";
import { useDiary } from "@/features/diary/diary";
import { ClientUpdate } from "@/features/messages/ClientUpdate";
import {
  useCapabilities,
  useCorrectDraft,
  useExtractDraft,
  useSaveHearing,
} from "@/lib/api/queries";
import { pickEngine, type SpeechLang } from "@/lib/audio/speech";

/**
 * Speak → Understand → Confirm → Share. Voice first: our own stream when the server has an
 * STT key, else the phone's speech recognition, else typing. Typing is always one tap away.
 */
export function CapturePage() {
  const navigate = useNavigate();
  const state = useCaptureStore((s) => s.state);
  const set = useCaptureStore((s) => s.set);
  const reset = useCaptureStore((s) => s.reset);
  const extract = useExtractDraft();
  const capabilities = useCapabilities();
  const fix = useCorrectDraft();
  const engine = pickEngine(capabilities.data?.stt.configured ?? false);
  const { case: caseId } = useSearch({ from: "/capture" });
  const diaryCases = useDiary().data?.cases ?? [];
  const chosen = diaryCases.find((c) => c.id === caseId);
  const [text, setText] = useState("");
  const [typing, setTyping] = useState(false);
  const [confirmed, setConfirmed] = useState<{ entry: ConfirmedHearing; id: string } | null>(null);
  const save = useSaveHearing();
  const fieldId = useId();

  const leave = () => {
    reset();
    save.reset();
    setConfirmed(null);
    void navigate({ to: "/" });
  };

  /** Save first; the client update is only offered for an entry that is in the diary. */
  const confirmAndSave = async (entry: ConfirmedHearing) => {
    if (!entry.case_id || !entry.outcome) return; // the card blocks this; keep types honest
    try {
      const saved = await save.mutateAsync({
        ...entry,
        case_id: entry.case_id,
        outcome: entry.outcome,
        tasks: entry.tasks.flatMap((t) =>
          t.owner ? [{ owner: t.owner, description: t.description }] : [],
        ),
      });
      setConfirmed({ entry, id: saved.id });
    } catch {
      // The card shows save.error; the lawyer's edits stay where they are.
    }
  };

  const understand = async (words: string, lang: SpeechLang = "en") => {
    const transcript = words.trim();
    if (!transcript) return;
    setText(transcript);
    set({ step: "processing", transcript });
    try {
      // The tapped case is not sent as pre-selected: the server would take it without
      // reading the words. Matching runs on the words, and withChosenCase asks the lawyer
      // when the two disagree.
      const draft = await extract.mutateAsync({
        transcript,
        language: lang === "ta" ? "ta" : "en",
      });
      const picked = chosen && {
        id: chosen.id,
        caseNumber: chosen.caseNumber,
        title: chosen.title,
      };
      set({ step: "review", draft: withChosenCase(draft, picked) });
    } catch (e) {
      set({
        step: "error",
        message: e instanceof Error ? e.message : "Could not understand the update",
        transcript,
      });
    }
  };

  if (confirmed) {
    const c = diaryCases.find((x) => x.id === confirmed.entry.case_id);
    return (
      <ClientUpdate
        entry={confirmed.entry}
        hearingId={confirmed.id}
        client={
          c
            ? {
                name: c.clientName,
                phone: c.clientPhone,
                language: c.clientLanguage,
                caseNumber: c.caseNumber,
              }
            : null
        }
        onDone={() => {
          setText("");
          leave();
        }}
      />
    );
  }

  if (state.step === "review") {
    return (
      <ConfirmCard
        draft={state.draft}
        tappedCaseId={chosen?.id}
        correct={(draft, utterance) => fix.mutateAsync({ draft, utterance })}
        engine={engine}
        onConfirm={(entry) => void confirmAndSave(entry)}
        saving={save.isPending}
        saveError={save.error ? save.error.message : null}
        onStartOver={() => {
          setText(state.draft.transcript);
          setTyping(true);
          reset();
        }}
        onDiscard={() => {
          setText("");
          leave();
        }}
      />
    );
  }

  const busy = state.step === "processing";
  const problem = state.step === "error" ? state.message : null;

  if (!typing && engine !== "none") {
    return (
      <VoiceCapture
        engine={engine}
        chosen={chosen}
        understanding={busy ? state.transcript : null}
        problem={problem}
        onClose={leave}
        onType={(soFar) => {
          if (soFar) setText(soFar);
          setTyping(true);
          reset();
        }}
        onHeard={(transcript, lang) => void understand(transcript, lang)}
      />
    );
  }

  return (
    <main className="mx-auto flex min-h-svh max-w-md flex-col px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+24px)]">
      <header className="flex items-center justify-between">
        <FrostedPill
          onClick={leave}
          aria-label="Close"
          className="w-11 justify-center border-line px-0"
        >
          <X aria-hidden="true" className="size-5" />
        </FrostedPill>
        {engine !== "none" && (
          <FrostedPill
            onClick={() => {
              setTyping(false);
              reset();
            }}
            className="border-line pl-3.5"
          >
            <Mic aria-hidden="true" className="size-[18px]" />
            Speak instead
          </FrostedPill>
        )}
      </header>

      <h1 className="mt-6 text-[34px] leading-[1.1] font-display tracking-[-0.01em]">
        {chosen ? chosen.title : "Type the update"}
      </h1>
      <p className="mt-1 text-[15px] leading-[1.45] font-medium text-ink-dim">
        {[
          chosen && `${chosen.caseNumber} · ${chosen.courtHall}.`,
          engine === "none"
            ? "Voice isn't available in this browser, so type what happened."
            : "Type what happened in the hearing.",
        ]
          .filter(Boolean)
          .join(" ")}
      </p>

      <label htmlFor={fieldId} className="sr-only">
        Hearing update
      </label>
      <textarea
        id={fieldId}
        rows={6}
        value={text}
        disabled={busy}
        onChange={(e) => setText(e.target.value)}
        placeholder="Ramesh versus Suresh, adjourned to 18th January for evidence. Client to bring the rent receipts."
        className="mt-6 w-full resize-none rounded-[28px] bg-surface p-5 text-[19px] leading-[1.45] text-ink outline-none placeholder:text-ink-dim focus:ring-2 focus:ring-ink"
      />

      <div className="mt-auto flex flex-col gap-3 pt-6">
        {problem && (
          <p role="alert" className="text-[15px] leading-[1.45] font-medium text-danger">
            {problem}. Your words are still here; try again.
          </p>
        )}
        <PrimaryButton onClick={() => void understand(text)} disabled={busy || !text.trim()}>
          {busy ? "Understanding…" : "Understand it"}
        </PrimaryButton>
      </div>
    </main>
  );
}
