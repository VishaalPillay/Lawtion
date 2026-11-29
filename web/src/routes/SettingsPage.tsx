import { Link, useNavigate } from "@tanstack/react-router";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Page } from "@/components/layout/Page";
import { resetOnboarding } from "@/features/onboarding/onboarding";
import { useCapabilities } from "@/lib/api/queries";

const LABELS = {
  stt: "Speech to text",
  llm: "AI extraction",
  translate: "Client message translation",
  tts: "Read aloud",
} as const;

export function SettingsPage() {
  const navigate = useNavigate();
  const { data, isPending, isError } = useCapabilities();
  return (
    <Page
      title="Settings"
      action={
        <Link
          to="/"
          className="flex h-11 items-center gap-1.5 rounded-full border border-line bg-pill pr-[18px] pl-3 text-[15px] font-medium text-ink backdrop-blur-[18px]"
        >
          <ChevronLeft aria-hidden="true" className="size-[18px]" />
          Today
        </Link>
      }
    >
      <h2 className="mb-2 text-[21px] leading-[1.2] font-display">AI services</h2>
      {isPending && <p className="text-[15px] font-medium text-ink-dim">Checking…</p>}
      {isError && (
        <p className="text-[15px] font-medium text-danger">Could not reach the server.</p>
      )}
      {data && (
        <ul className="border-b border-line">
          {(Object.keys(LABELS) as (keyof typeof LABELS)[]).map((key) => {
            const cap = data[key];
            return (
              <li
                key={key}
                className="flex min-h-14 items-center justify-between gap-3 border-t border-line py-3"
              >
                <span className="text-lg font-medium">{LABELS[key]}</span>
                <span
                  className={
                    cap.configured
                      ? "text-[15px] font-medium text-positive"
                      : "text-[15px] font-medium text-ink-dim"
                  }
                >
                  {cap.configured ? cap.provider : `${cap.provider} · key not set`}
                </span>
              </li>
            );
          })}
        </ul>
      )}

      <h2 className="mt-8 mb-2 text-[21px] leading-[1.2] font-display">This device</h2>
      <ul className="border-b border-line">
        <li className="border-t border-line">
          <button
            type="button"
            onClick={() => {
              resetOnboarding();
              void navigate({ to: "/welcome" });
            }}
            className="flex min-h-14 w-full items-center justify-between gap-3 py-3 text-left text-lg font-medium"
          >
            Show the welcome again
            <ChevronRight aria-hidden="true" className="size-5 text-ink-dim" />
          </button>
        </li>
      </ul>
    </Page>
  );
}
