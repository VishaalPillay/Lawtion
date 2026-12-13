import { useBlocker, useNavigate, useSearch } from "@tanstack/react-router";
import { ChevronLeft, Mic } from "lucide-react";
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { useBack } from "@/components/layout/BackButton";
import { FrostedPill, PrimaryButton } from "@/components/ui/PillButton";
import { AnswerView } from "@/features/capture/AnswerView";
import { CaseEditPreview, IntakePreview, PaymentPreview } from "@/features/capture/DraftPreview";
import type { Edits } from "@/features/capture/intakeEdits";
import { inputLanguageOf, stepFor, stepForChoice } from "@/features/capture/intent";
import { KeptOnPhone } from "@/features/capture/KeptOnPhone";
import { type CaptureState, useCaptureStore } from "@/features/capture/store";
import { VoiceCapture } from "@/features/capture/VoiceCapture";
import { WhichOne } from "@/features/capture/WhichOne";
import { ConfirmCard, type ConfirmedHearing } from "@/features/confirm/ConfirmCard";
import { withChosenCase } from "@/features/confirm/draft";
import { appearanceFee, type HearingFee, useDiary } from "@/features/diary/diary";
import { ClientUpdate } from "@/features/messages/ClientUpdate";
import { FeeAsk } from "@/features/money/FeeAsk";
import type { HearingDraft, NewCaseDraft, UnderstandResult } from "@/lib/api/client";
import { useCapabilities, useCorrectDraft, useSaveHearing, useUnderstand } from "@/lib/api/queries";
import { warmAudio } from "@/lib/audio/mic";
import { type Checked, pickEngine, type SpeechLang, type Understanding } from "@/lib/audio/speech";
import { isNetworkFailure } from "@/lib/offline/network";
import { getQueued, queueUpdate, removeQueued } from "@/lib/offline/outbox";

/**
 * The one mic: Speak → Understand → the screen for what was meant. A hearing update goes to
 * the confirm card and on to the client message; a new case or payment shows its card; a
 * question gets a spoken answer; "unclear" asks which. Voice first: our own stream when the server has an
 * STT key, else the phone's speech recognition, else typing. Typing is always one tap away.
 */
export function CapturePage() {
  const navigate = useNavigate();
  const state = useCaptureStore((s) => s.state);
  const set = useCaptureStore((s) => s.set);
  const reset = useCaptureStore((s) => s.reset);
  const understandWords = useUnderstand();
  const capabilities = useCapabilities();
  const engine = pickEngine(capabilities.data?.stt.configured ?? false);
  const { case: caseId, outbox: outboxId, listen } = useSearch({ from: "/capture" });
  /**
   * The lawyer tapped a mic to get here (or back to it): start listening at once, that tap
   * counts. Off again once something is heard or typed.
   */
  const [listenNow, setListenNow] = useState(listen === true);
  /** The outbox item being checked, if this update was kept on the phone while offline. */
  const fromOutbox = useRef<string | null>(outboxId ?? null);
  const [kept, setKept] = useState(false);
  const diaryCases = useDiary().data?.cases ?? [];
  const chosen = diaryCases.find((c) => c.id === caseId);
  const [text, setText] = useState("");
  const [typing, setTyping] = useState(false);
  /**
   * A new-case card waiting while the lawyer adds what's missing by voice ("Add by voice").
   * The next words are read together with the card's own, as a new case, and the card comes
   * back with the lawyer's own changes still on top.
   */
  const [adding, setAdding] = useState<{ draft: NewCaseDraft; edits: Edits } | null>(null);
  /** The saved hearing; `fee` while "did they pay?" is still to be asked. */
  const [confirmed, setConfirmed] = useState<{
    entry: ConfirmedHearing;
    id: string;
    fee: HearingFee | null;
  } | null>(null);
  const save = useSaveHearing();
  const correction = useCorrectDraft();
  const fieldId = useId();
  const back = useBack("/");
  /** Set on the way out, so the card is cleared once this screen has gone. */
  const leaving = useRef(false);

  const leave = () => {
    // Adding to a new-case card by voice: back is the card, as it was, not out of the screen.
    if (adding) return backToCard(adding);
    leaving.current = true;
    back();
  };

  const backToCard = (card: { draft: NewCaseDraft; edits: Edits }) => {
    setAdding(null);
    set({ step: "intake", draft: card.draft, edits: card.edits });
  };

  // Cleared after leaving, not before: clearing first would flash the mic on the way out.
  useEffect(() => () => void (leaving.current && reset()), [reset]);

  // A fresh tap on a mic starts clean, whatever card was left behind. `listen` then comes out
  // of the address, so coming back here later doesn't record by itself.
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, for the link that opened this.
  useLayoutEffect(() => {
    if (!listen && !outboxId) return;
    reset();
    if (listen) {
      void navigate({
        to: "/capture",
        search: { ...(caseId ? { case: caseId } : {}) },
        replace: true,
      });
    }
  }, []);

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
      const fee = saved.fee && !saved.fee.paid ? saved.fee : null;
      setConfirmed({
        entry,
        id: saved.id,
        fee: fee && { amountPaise: fee.amount_paise, paid: false, receiptNo: null },
      });
      // In the diary now: it no longer waits on the phone.
      if (fromOutbox.current) void removeQueued(fromOutbox.current);
      fromOutbox.current = null;
    } catch {
      // The card shows save.error; the lawyer's edits stay where they are.
    }
  };

  /**
   * No signal: keep the words on the phone instead of losing them. They wait on Today until
   * there is a network, and are checked on the confirm card like any update. False only if
   * the phone can't store them either.
   */
  const keepOnPhone = async (transcript: string, lang: SpeechLang): Promise<boolean> => {
    if (!fromOutbox.current) {
      try {
        fromOutbox.current = await queueUpdate({
          text: transcript,
          // The phone's store keeps the script languages; mixed speech is read as English.
          language: lang === "ta" || lang === "hi" ? lang : "en",
          caseId: chosen?.id,
        });
      } catch {
        return false;
      }
    }
    reset();
    setKept(true);
    return true;
  };

  /** The hearing card asks which case when the words name another than the one tapped. */
  const settleCase = (draft: HearingDraft) =>
    withChosenCase(
      draft,
      chosen && { id: chosen.id, caseNumber: chosen.caseNumber, title: chosen.title },
    );

  /** Back to the words, to fix what was heard. */
  const editWords = (transcript: string) => {
    setText(transcript);
    setTyping(true);
    reset();
  };

  /** Back to the mic for the new-case card's missing details, listening; the card waits. */
  const addByVoice = (draft: NewCaseDraft, edits: Edits) => {
    warmAudio(); // inside the tap: iOS only lets audio start from it
    setListenNow(true);
    setAdding({ draft, edits });
    setText("");
    setTyping(false);
    reset();
  };

  /** Back to the mic, for the next thing to say: it listens straight away. */
  const speakAgain = () => {
    warmAudio(); // inside the tap: iOS only lets audio start from it
    setListenNow(true);
    setText("");
    setTyping(false);
    reset();
  };

  // The phone's own back, on a card: one step, to the words, not out of the screen (which
  // would lose the card). On the mic, the typing screen or a saved entry it leaves as usual.
  useBlocker({
    enableBeforeUnload: false,
    shouldBlockFn: ({ action }) => {
      if (action !== "BACK" || leaving.current) return false;
      if (!confirmed && !kept) {
        if (adding) {
          backToCard(adding);
          return true;
        }
        const now = useCaptureStore.getState().state;
        if (
          now.step === "intake" ||
          now.step === "payment" ||
          now.step === "review" ||
          now.step === "edit"
        ) {
          editWords(now.draft.transcript);
          return true;
        }
        if (now.step === "answer" || now.step === "choose") {
          editWords(now.transcript);
          return true;
        }
      }
      leaving.current = true;
      return false;
    },
  });

  /**
   * The reading the speech socket sent, if any. A spoken answer or "which did you mean?"
   * waits for the AI check, so nothing is read out or asked twice; any other card shows at
   * once and the check's changes follow (`later`).
   */
  const fromSocket = async (
    heard: Understanding,
  ): Promise<{ result: UnderstandResult; later: Promise<Checked | null> | null } | null> => {
    const first = await heard.first;
    if (!first) return null;
    if (!first.ai_pending) return { result: first, later: null };
    if (first.intent === "unclear" || first.intent === "question") {
      return { result: (await heard.last)?.result ?? first, later: null };
    }
    return { result: first, later: heard.last };
  };

  /**
   * The AI check came back after a card was shown. Applied only while that card is still on
   * screen: the hearing card marks the changes (a field the lawyer set stays theirs); the
   * read-only new-case and payment cards are simply replaced. A hearing card is never swapped
   * for another kind of card under the lawyer's finger.
   */
  const applyCheck = (shown: CaptureState, checked: Checked | null, transcript: string) => {
    if (!checked || checked.changed.length === 0) return;
    if (useCaptureStore.getState().state !== shown) return;
    const { result, changed } = checked;
    if (shown.step === "review") {
      if (result.intent === "hearing_update" && result.hearing) {
        set({ ...shown, improved: { draft: result.hearing, changed } });
      }
    } else if (shown.step === "intake" || shown.step === "payment") {
      const next = stepFor(result, transcript, settleCase);
      if (next.step !== "error") set(next);
    }
  };

  /**
   * "Add by voice" on a new-case card: the card's words and the new ones read together as a
   * new case. The card comes back whatever happens, with the lawyer's own changes on top: a
   * failed read never loses it.
   */
  const addToCase = async (
    card: { draft: NewCaseDraft; edits: Edits },
    words: string,
    lang: SpeechLang,
  ) => {
    setAdding(null);
    const transcript = `${card.draft.transcript.trim()} ${words}`;
    const back = (draft: NewCaseDraft) => set({ step: "intake", draft, edits: card.edits });
    if (!navigator.onLine) return back(card.draft);
    set({ step: "processing", transcript: words });
    try {
      const result = await understandWords.mutateAsync({
        transcript,
        language: inputLanguageOf(lang),
        screen: "new_case",
      });
      back(result.new_case ?? card.draft);
    } catch {
      back(card.draft);
    }
  };

  const understand = async (words: string, lang: SpeechLang = "en", heard?: Understanding) => {
    const transcript = words.trim();
    if (!transcript) return heard?.close();
    setText(transcript);
    if (adding) {
      // The speech socket read these words alone; they belong to the card waiting.
      heard?.close();
      return addToCase(adding, transcript, lang);
    }
    if (!navigator.onLine && (await keepOnPhone(transcript, lang))) return heard?.close();
    set({ step: "processing", transcript });
    try {
      // The tapped case is not sent as pre-selected: the server would take it without
      // reading the words. Matching runs on the words, and withChosenCase asks the lawyer
      // when the two disagree. Spoken words were usually read on the speech socket already;
      // if not, ask over HTTP.
      const read = heard ? await fromSocket(heard) : null;
      const result =
        read?.result ??
        (await understandWords.mutateAsync({ transcript, language: inputLanguageOf(lang) }));
      const next = stepFor(result, transcript, settleCase);
      // A question kept on the phone is done once it is answered: nothing to save.
      if (next.step === "answer" && fromOutbox.current) {
        void removeQueued(fromOutbox.current);
        fromOutbox.current = null;
      }
      set(next);
      const later = read?.later;
      if (later) {
        const shown = useCaptureStore.getState().state;
        void later.then((checked) => applyCheck(shown, checked, transcript));
      }
    } catch (e) {
      // Fell over on the way (fetch couldn't connect): keep it. If the phone can't store it
      // either, the plain error below shows and the words stay on screen.
      if (isNetworkFailure(e) && (await keepOnPhone(transcript, lang))) return;
      set({
        step: "error",
        message: e instanceof Error ? e.message : "Could not understand the update",
        transcript,
      });
    }
  };

  // Opened from Today to check an update kept while offline: read it now.
  const opened = useRef(false);
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs once, for the id in the link.
  useEffect(() => {
    if (!outboxId || opened.current) return;
    opened.current = true;
    void getQueued(outboxId).then((item) => {
      if (!item?.text) return;
      setTyping(true);
      void understand(item.text, item.language);
    });
  }, [outboxId]);

  // It says "Back to Today", so that is where it goes.
  if (kept) {
    return (
      <KeptOnPhone
        onDone={() => {
          leaving.current = true;
          void navigate({ to: "/", replace: true });
        }}
      />
    );
  }

  if (confirmed) {
    const c = diaryCases.find((x) => x.id === confirmed.entry.case_id);
    if (confirmed.fee) {
      return (
        <FeeAsk
          hearingId={confirmed.id}
          hearingDate={confirmed.entry.hearing_date}
          amountPaise={confirmed.fee.amountPaise}
          client={
            c?.clientName
              ? { name: c.clientName, phone: c.clientPhone, language: c.clientLanguage }
              : null
          }
          onDone={() => setConfirmed({ ...confirmed, fee: null })}
        />
      );
    }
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
                // No number yet: the message names the case by its parties, as the server does.
                caseNumber: c.caseNumber || c.title,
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

  if (state.step === "choose") {
    return (
      <WhichOne
        transcript={state.transcript}
        choices={state.choices}
        onPick={(choice) => set(stepForChoice(choice, settleCase))}
        onEditWords={() => editWords(state.transcript)}
        onClose={leave}
      />
    );
  }

  if (state.step === "answer") {
    return (
      <AnswerView
        transcript={state.transcript}
        answer={state.answer}
        plan={state.plan}
        serverVoice={
          (capabilities.data?.tts.configured ?? false) && state.answer.speech_lang === "en"
        }
        onAskAgain={speakAgain}
        onEditWords={() => editWords(state.transcript)}
        onClose={leave}
      />
    );
  }

  if (state.step === "edit") {
    return (
      <CaseEditPreview
        draft={state.draft}
        tappedCaseId={chosen?.id}
        onSpeakAgain={speakAgain}
        onEditWords={() => editWords(state.draft.transcript)}
        onClose={leave}
      />
    );
  }

  if (state.step === "intake" || state.step === "payment") {
    const frame = {
      onEditWords: () => editWords(state.draft.transcript),
      onClose: leave,
    };
    return state.step === "intake" ? (
      <IntakePreview
        draft={state.draft}
        edits={state.edits}
        onAddByVoice={(edits) => addByVoice(state.draft, edits)}
        onFiled={(caseId) => {
          // Off to the shelf first, then clear the card: clearing first would flash the mic.
          void navigate({ to: "/cases", search: { filed: caseId }, replace: true }).then(() =>
            reset(),
          );
        }}
        {...frame}
      />
    ) : (
      <PaymentPreview draft={state.draft} onSpeakAgain={speakAgain} {...frame} />
    );
  }

  if (state.step === "review") {
    return (
      <ConfirmCard
        draft={state.draft}
        tappedCaseId={chosen?.id}
        engine={engine}
        improved={state.improved}
        onCorrect={(draft, utterance) => correction.mutateAsync({ draft, utterance })}
        onConfirm={(entry) => void confirmAndSave(entry)}
        appearanceFee={(id) => appearanceFee(diaryCases.find((c) => c.id === id))}
        saving={save.isPending}
        saveError={save.error ? save.error.message : null}
        onStartOver={() => {
          setText(state.draft.transcript);
          setTyping(true);
          reset();
        }}
        onDiscard={() => {
          // The lawyer threw this update away: it no longer waits on the phone either.
          if (fromOutbox.current) void removeQueued(fromOutbox.current);
          fromOutbox.current = null;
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
        chosen={
          adding
            ? {
                title: "Add to the new case",
                caseNumber: "Say what's missing. What you set on the card stays.",
                courtHall: "",
              }
            : chosen
        }
        understanding={busy ? state.transcript : null}
        problem={problem}
        listenNow={listenNow}
        onClose={leave}
        onType={(soFar) => {
          setListenNow(false);
          if (soFar) setText(soFar);
          setTyping(true);
          reset();
        }}
        onHeard={(transcript, lang, heard) => {
          setListenNow(false);
          void understand(transcript, lang, heard);
        }}
      />
    );
  }

  return (
    <main className="mx-auto flex min-h-svh max-w-md flex-col px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-[calc(env(safe-area-inset-bottom)+24px)]">
      <header className="flex items-center justify-between">
        <FrostedPill onClick={leave} className="border-line pl-3">
          <ChevronLeft aria-hidden="true" className="size-[18px]" />
          Back
        </FrostedPill>
        {engine !== "none" && (
          <FrostedPill
            onClick={() => {
              warmAudio();
              setListenNow(true);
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
        {chosen ? chosen.title : "Type it"}
      </h1>
      <p className="mt-1 text-[15px] leading-[1.45] font-medium text-ink-dim">
        {[
          chosen && `${[chosen.caseNumber, chosen.courtHall].filter(Boolean).join(" · ")}.`,
          engine === "none"
            ? "Voice isn't available in this browser, so type it."
            : "A hearing update, a new case, a payment, or a question.",
        ]
          .filter(Boolean)
          .join(" ")}
      </p>

      <label htmlFor={fieldId} className="sr-only">
        What to note or ask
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
