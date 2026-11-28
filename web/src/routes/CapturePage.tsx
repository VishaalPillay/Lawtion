import { Mic } from "lucide-react";
import { useState } from "react";
import { Page } from "@/components/layout/Page";
import { DraftPreview } from "@/features/confirm/DraftPreview";
import { useExtractDraft } from "@/lib/api/queries";

/**
 * Speak -> Understand. Voice capture lands with workstream A (lib/audio);
 * the typing fallback is already wired end-to-end to POST /api/drafts/extract.
 */
export function CapturePage() {
  const [text, setText] = useState("");
  const extract = useExtractDraft();

  return (
    <Page title="New hearing update">
      <div className="mb-6 flex flex-col items-center gap-3">
        <button
          type="button"
          disabled
          aria-label="Start recording (coming soon)"
          className="flex size-24 items-center justify-center rounded-full bg-navy-900 text-gold-500 opacity-60"
        >
          <Mic className="size-10" />
        </button>
        <p className="text-sm text-navy-500">Voice capture is coming. Type the update for now.</p>
      </div>

      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim()) extract.mutate(text.trim());
        }}
      >
        <label htmlFor="transcript" className="text-sm font-medium">
          Type instead
        </label>
        <textarea
          id="transcript"
          rows={4}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Ramesh versus Suresh, adjourned to 14th January..."
          className="w-full rounded-xl border border-cream-200 bg-white p-3 text-base"
        />
        <button
          type="submit"
          disabled={extract.isPending || !text.trim()}
          className="min-h-12 w-full rounded-xl bg-navy-900 font-semibold text-cream-50 disabled:opacity-50"
        >
          {extract.isPending ? "Understanding..." : "Understand"}
        </button>
      </form>

      {extract.isError && <p className="mt-4 text-danger-600">{extract.error.message}</p>}
      {extract.data && (
        <div className="mt-6">
          <DraftPreview draft={extract.data} />
        </div>
      )}
    </Page>
  );
}
