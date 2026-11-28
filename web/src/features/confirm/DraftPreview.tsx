import type { HearingDraft } from "@/lib/api/client";
import { FieldStatusBadge } from "./FieldStatusBadge";

/** Placeholder confirm card. TODO(workstream A): editable fields, case picker, confirm & save. */
export function DraftPreview({ draft }: { draft: HearingDraft }) {
  const rows = [
    ["Outcome", draft.outcome],
    ["Next date", draft.next_date],
    ["Purpose", draft.next_purpose],
  ] as const;
  return (
    <section className="space-y-3 rounded-xl border border-cream-200 bg-white p-4">
      {rows.map(([label, field]) => (
        <div key={label} className="flex items-center justify-between gap-2">
          <div>
            <div className="text-xs uppercase tracking-wide text-navy-500">{label}</div>
            <div className="font-semibold">{field?.value ?? "-"}</div>
          </div>
          {field?.status && <FieldStatusBadge status={field.status} />}
        </div>
      ))}
      {draft.flags?.map((flag) => (
        <p key={flag} className="rounded-lg bg-amber-100 p-2 text-sm text-amber-600">
          {flag}
        </p>
      ))}
    </section>
  );
}
