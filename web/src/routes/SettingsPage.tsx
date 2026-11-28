import { Page } from "@/components/layout/Page";
import { useCapabilities } from "@/lib/api/queries";

const LABELS = {
  stt: "Speech to text",
  llm: "AI extraction",
  translate: "Client message translation",
  tts: "Read aloud",
} as const;

export function SettingsPage() {
  const { data, isPending, isError } = useCapabilities();
  return (
    <Page title="Settings">
      <h2 className="mb-2 font-semibold">AI services</h2>
      {isPending && <p className="text-navy-500">Checking...</p>}
      {isError && <p className="text-danger-600">Could not reach the server.</p>}
      {data && (
        <ul className="divide-y divide-cream-200 rounded-xl border border-cream-200 bg-white">
          {(Object.keys(LABELS) as (keyof typeof LABELS)[]).map((key) => {
            const cap = data[key];
            return (
              <li key={key} className="flex items-center justify-between gap-3 p-3">
                <span>{LABELS[key]}</span>
                <span className={cap.configured ? "text-teal-600" : "text-navy-500"}>
                  {cap.configured ? cap.provider : `${cap.provider} · key not set`}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Page>
  );
}
