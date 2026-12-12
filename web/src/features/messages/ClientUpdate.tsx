import { Check, CircleAlert, CircleCheck, Copy, Pencil, Share2 } from "lucide-react";
import { useId, useState } from "react";
import { FrostedPill, PrimaryLink, SecondaryButton } from "@/components/ui/PillButton";
import { Segmented } from "@/components/ui/Segmented";
import type { ConfirmedHearing } from "@/features/confirm/ConfirmCard";
import { useClientMessage, useMarkShared } from "@/lib/api/queries";
import { buildClientMessage, LANGUAGES, type MessageLanguage } from "./compose";
import { displayPhone, whatsappLink } from "./whatsapp";

export interface ClientOnFile {
  name: string;
  phone: string;
  language: MessageLanguage;
  caseNumber: string;
}

interface ClientUpdateProps {
  /** The message says only what happened in court: whether a fee was charged is not in it. */
  entry: Omit<ConfirmedHearing, "appeared">;
  /** The saved hearing. With it, the server drafts the message (checked templates, Sarvam). */
  hearingId?: string | null;
  client: ClientOnFile | null;
  onDone: () => void;
}

/**
 * Client update (Save → **Share**). The message is drafted from the confirmed entry in the
 * client's language with an English reading for the lawyer, who can edit it, then shares it.
 * Nothing is ever sent automatically: WhatsApp opens with the text ready and the lawyer sends.
 */
export function ClientUpdate({ entry, hearingId = null, client, onDone }: ClientUpdateProps) {
  const [language, setLanguage] = useState<MessageLanguage>(client?.language ?? "ta");
  const [edits, setEdits] = useState<Partial<Record<MessageLanguage, string>>>({});
  const [editing, setEditing] = useState(false);
  const [copied, setCopied] = useState(false);
  const [shared, setShared] = useState(false);
  const fieldId = useId();

  // The saved hearing's message comes from the server (POST /api/hearings/{id}/message).
  // Until it arrives, or if the server can't be reached, the on-device draft stands in.
  const server = useClientMessage(hearingId, language);
  const markShared = useMarkShared(hearingId);
  const local = buildClientMessage(
    {
      clientName: client?.name ?? "",
      caseNumber: client?.caseNumber ?? "",
      outcome: entry.outcome,
      hearingDate: entry.hearing_date,
      today: new Date().toLocaleDateString("en-CA"), // YYYY-MM-DD, device-local
      nextDate: entry.next_date,
      purpose: entry.next_purpose,
      clientTasks: entry.tasks.filter((t) => t.owner === "client").map((t) => t.description),
    },
    language,
  );
  const message = server.data
    ? {
        body: server.data.body,
        gloss: server.data.gloss_en ?? null,
        flags: server.data.flags ?? [],
      }
    : local;
  const edited = edits[language] !== undefined && edits[language] !== message.body;
  const text = edits[language] ?? message.body;
  const firstName = client?.name.split(" ")[0];
  const canShareElsewhere =
    typeof navigator !== "undefined" && typeof navigator.share === "function";

  // The lawyer shares; the diary only notes that they did, with the text as it went out.
  const onShared = () => {
    setShared(true);
    if (!hearingId) return;
    markShared.mutate({
      language,
      body: text,
      gloss_en: message.gloss ?? null,
      source: server.data?.source ?? "template",
    });
  };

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
    <main className="mx-auto max-w-md px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-64">
      <header className="flex min-h-11 items-center justify-between gap-4">
        <span className="flex items-center gap-1.5 text-[15px] font-medium text-positive">
          <CircleCheck aria-hidden="true" className="size-[18px]" />
          Entry checked
        </span>
        <FrostedPill onClick={onDone} className="border-line">
          Done
        </FrostedPill>
      </header>

      <h1 className="mt-5 text-[34px] leading-[1.1] font-display tracking-[-0.01em]">
        {firstName ? `Tell ${firstName}` : "Tell your client"}
      </h1>
      <p className="mt-1 text-[15px] leading-[1.45] font-medium text-ink-dim">
        {client
          ? `${client.name} · ${displayPhone(client.phone)}`
          : "No client phone on file for this case."}
      </p>

      <Segmented
        label="Message language"
        options={LANGUAGES}
        value={language}
        onChange={(l) => {
          setLanguage(l);
          setEditing(false);
        }}
        className="mt-5"
      />

      {message.flags.length > 0 && !edited && (
        <ul className="mt-4 flex flex-col gap-2 rounded-[28px] bg-caution/10 p-5 text-[15px] leading-[1.45] font-medium">
          {message.flags.map((flag) => (
            <li key={flag} className="flex gap-2">
              <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-caution" />
              {flag}
            </li>
          ))}
        </ul>
      )}

      <section aria-label="Message to the client" className="mt-4 rounded-[28px] bg-surface p-6">
        {editing ? (
          <>
            <label htmlFor={fieldId} className="sr-only">
              Edit the message
            </label>
            <textarea
              id={fieldId}
              lang={language}
              rows={12}
              value={text}
              onChange={(e) => setEdits((prev) => ({ ...prev, [language]: e.target.value }))}
              className="w-full resize-none rounded-[12px] border border-line bg-ground p-4 text-[17px] leading-[1.6] outline-none focus:border-ink"
            />
          </>
        ) : (
          <p lang={language} className="text-[19px] leading-[1.6] whitespace-pre-line">
            {text}
          </p>
        )}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <FrostedPill onClick={() => setEditing((v) => !v)} className="border-line pl-3.5">
            {editing ? (
              <Check aria-hidden="true" className="size-4" />
            ) : (
              <Pencil aria-hidden="true" className="size-4" />
            )}
            {editing ? "Done editing" : "Edit"}
          </FrostedPill>
          {edited && (
            <button
              type="button"
              onClick={() => setEdits((prev) => ({ ...prev, [language]: undefined }))}
              className="min-h-11 text-[15px] font-medium underline underline-offset-4"
            >
              Undo my edits
            </button>
          )}
        </div>
      </section>

      {message.gloss && (
        <details className="mt-4 px-1" open>
          <summary className="flex min-h-11 cursor-pointer items-center text-[17px] font-medium">
            What this says in English
          </summary>
          <p className="mt-1 text-[15px] leading-[1.55] whitespace-pre-line text-ink-dim">
            {message.gloss}
          </p>
          {edited && (
            <p className="mt-2 text-[15px] font-medium text-ink-dim">
              This reads the draft before your edits.
            </p>
          )}
        </details>
      )}

      {/* Sharing is always the lawyer's tap, and it happens in WhatsApp. */}
      <div className="fixed inset-x-0 bottom-0 z-10 bg-ground/95 px-6 pt-3 pb-[calc(env(safe-area-inset-bottom)+20px)] backdrop-blur-[18px]">
        <div className="mx-auto flex max-w-md flex-col gap-2.5">
          {shared && (
            <p
              className="flex items-center gap-1.5 text-[15px] font-medium text-positive"
              aria-live="polite"
            >
              <CircleCheck aria-hidden="true" className="size-4" />
              WhatsApp opened with the message. Press send there.
            </p>
          )}
          <PrimaryLink
            href={whatsappLink(client?.phone ?? null, text)}
            target="_blank"
            rel="noopener noreferrer"
            onClick={onShared}
          >
            {shared ? "Open WhatsApp again" : "Share on WhatsApp"}
          </PrimaryLink>
          <div className="flex gap-2.5">
            <SecondaryButton onClick={copy} className="gap-2">
              {copied ? (
                <Check aria-hidden="true" className="size-4" />
              ) : (
                <Copy aria-hidden="true" className="size-4" />
              )}
              {copied ? "Copied" : "Copy text"}
            </SecondaryButton>
            {canShareElsewhere && (
              <SecondaryButton
                onClick={() => {
                  navigator.share({ text }).then(onShared, () => {});
                }}
                className="gap-2"
              >
                <Share2 aria-hidden="true" className="size-4" />
                Other apps
              </SecondaryButton>
            )}
          </div>
          <p className="text-[13px] leading-[1.45] font-medium text-ink-dim">
            {hearingId ? "Saved to the diary. " : ""}Never sent automatically.
            {hearingId && server.isError ? " Showing the on-device draft." : ""}
          </p>
        </div>
      </div>
    </main>
  );
}
