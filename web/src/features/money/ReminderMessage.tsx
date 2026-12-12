import { Check, Copy, Pencil } from "lucide-react";
import { useId, useState } from "react";
import { FrostedPill, PrimaryLink, SecondaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import { LANGUAGES, type MessageLanguage } from "@/features/messages/compose";
import { whatsappLink } from "@/features/messages/whatsapp";
import { useFeeReminder } from "./money";

/**
 * The polite reminder for one hearing's unpaid fee, in the client's language, drafted by the
 * server from a template (the name, the case number, the day and the amount; no case facts).
 * The lawyer can edit it, then copies it or opens WhatsApp with it. Never sent by LAWTION.
 */
export function ReminderMessage({
  hearingId,
  phone,
  language: start,
}: {
  hearingId: string;
  phone: string | null;
  language: MessageLanguage;
}) {
  const [language, setLanguage] = useState<MessageLanguage>(start);
  const [edits, setEdits] = useState<Partial<Record<MessageLanguage, string>>>({});
  const [editing, setEditing] = useState(false);
  const [copied, setCopied] = useState(false);
  const fieldId = useId();
  const draft = useFeeReminder(hearingId, language);
  const text = edits[language] ?? draft.data?.body ?? "";

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setEditing(true); // Clipboard blocked: open the text so it can be selected by hand.
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <Segmented
        label="Reminder language"
        options={LANGUAGES}
        value={language}
        onChange={(l) => {
          setLanguage(l);
          setEditing(false);
        }}
      />
      <section aria-label="Reminder to the client" className="rounded-[28px] bg-ground p-6">
        {draft.isPending ? (
          <p className="text-[17px] text-ink-dim">Writing it…</p>
        ) : draft.isError ? (
          <p role="alert" className="text-[17px] text-danger">
            Couldn't draft the reminder. Check the connection and try again.
          </p>
        ) : editing ? (
          <>
            <label htmlFor={fieldId} className="sr-only">
              Edit the reminder
            </label>
            <textarea
              id={fieldId}
              lang={language}
              rows={8}
              value={text}
              onChange={(e) => setEdits((prev) => ({ ...prev, [language]: e.target.value }))}
              className="w-full resize-none rounded-[12px] border border-line bg-surface p-4 text-[17px] leading-[1.6] outline-none focus:border-ink"
            />
          </>
        ) : (
          <p lang={language} className="text-[19px] leading-[1.6] whitespace-pre-line">
            {text}
          </p>
        )}
        {draft.data && (
          <FrostedPill onClick={() => setEditing((v) => !v)} className="mt-4 border-line pl-3.5">
            {editing ? (
              <Check aria-hidden="true" className="size-4" />
            ) : (
              <Pencil aria-hidden="true" className="size-4" />
            )}
            {editing ? "Done editing" : "Edit"}
          </FrostedPill>
        )}
      </section>
      {draft.data?.gloss_en && language !== "en" && (
        <details className="px-1">
          <summary className="flex min-h-11 cursor-pointer items-center text-[17px] font-medium">
            What this says in English
          </summary>
          <p className="mt-1 text-[15px] leading-[1.55] whitespace-pre-line text-ink-dim">
            {draft.data.gloss_en}
          </p>
        </details>
      )}
      {/* Sharing is the lawyer's own tap; WhatsApp opens with the text and they press send. */}
      <div className="flex flex-col gap-2.5">
        <PrimaryLink
          href={whatsappLink(phone, text)}
          target="_blank"
          rel="noopener noreferrer"
          aria-disabled={!text}
          className={text ? undefined : "pointer-events-none opacity-50"}
        >
          Share on WhatsApp
        </PrimaryLink>
        <SecondaryButton onClick={copy} disabled={!text} className="gap-2">
          {copied ? (
            <Check aria-hidden="true" className="size-4" />
          ) : (
            <Copy aria-hidden="true" className="size-4" />
          )}
          {copied ? "Copied" : "Copy text"}
        </SecondaryButton>
      </div>
    </div>
  );
}
