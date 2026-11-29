import { Link, useNavigate } from "@tanstack/react-router";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { Page } from "@/components/layout/Page";
import { resetOnboarding } from "@/features/onboarding/onboarding";
import { INSTALL_LABEL, IosInstallSheet } from "@/features/settings/InstallApp";
import {
  useCapabilities,
  useDeleteWorkspace,
  useSetAiConsent,
  useWorkspace,
} from "@/lib/api/queries";
import { useInstall } from "@/lib/pwa/install";

const LABELS = {
  stt: "Speech to text",
  llm: "AI extraction",
  translate: "Client message translation",
  tts: "Read aloud",
} as const;

export function SettingsPage() {
  const navigate = useNavigate();
  const { data, isPending, isError } = useCapabilities();
  const workspace = useWorkspace();
  const setConsent = useSetAiConsent();
  const remove = useDeleteWorkspace();
  const consent = workspace.data?.ai_consent ?? false;
  const install = useInstall();
  const [steps, setSteps] = useState(false);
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

      <h2 className="mt-8 mb-2 text-[21px] leading-[1.2] font-display">Privacy</h2>
      <ul className="border-b border-line">
        <li className="flex min-h-14 items-center justify-between gap-4 border-t border-line py-3">
          <span>
            <span id="ai-consent-label" className="block text-lg font-medium">
              Allow AI services
            </span>
            <span className="block text-[15px] leading-[1.45] font-medium text-ink-dim">
              Off: nothing you say leaves LAWTION's own rules. On: hearing text may go to the AI
              services above to read it more accurately.
            </span>
          </span>
          <button
            type="button"
            role="switch"
            aria-checked={consent}
            aria-labelledby="ai-consent-label"
            disabled={!workspace.data || setConsent.isPending}
            onClick={() => setConsent.mutate(!consent)}
            className={`relative h-8 w-14 shrink-0 rounded-full transition-colors disabled:opacity-50 ${
              consent ? "bg-ink" : "bg-line"
            }`}
          >
            <span
              aria-hidden="true"
              className={`absolute top-1 size-6 rounded-full bg-ground transition-[left] ${
                consent ? "left-7" : "left-1"
              }`}
            />
          </button>
        </li>
        <li className="border-t border-line">
          <button
            type="button"
            disabled={remove.isPending}
            onClick={() => {
              const sure = window.confirm(
                "Delete every case, hearing, task and message in this diary? This cannot be undone.",
              );
              if (!sure) return;
              remove.mutate(undefined, { onSuccess: () => void navigate({ to: "/" }) });
            }}
            className="flex min-h-14 w-full items-center justify-between gap-3 py-3 text-left text-lg font-medium text-danger"
          >
            {remove.isPending ? "Deleting…" : "Delete my data"}
            <ChevronRight aria-hidden="true" className="size-5" />
          </button>
        </li>
      </ul>
      {(setConsent.isError || remove.isError) && (
        <p role="alert" className="mt-2 text-[15px] font-medium text-danger">
          {(setConsent.error ?? remove.error)?.message}
        </p>
      )}
      {workspace.data?.kind === "demo" && (
        <p className="mt-2 text-[15px] leading-[1.45] font-medium text-ink-dim">
          This is a demo diary with fictional cases. Deleting it starts a fresh one.
        </p>
      )}

      <h2 className="mt-8 mb-2 text-[21px] leading-[1.2] font-display">This device</h2>
      <ul className="border-b border-line">
        <li className="border-t border-line">
          {install.state === "installed" || install.state === "unavailable" ? (
            <p className="flex min-h-14 items-center py-3 text-lg font-medium text-ink-dim">
              {INSTALL_LABEL[install.state]}
            </p>
          ) : (
            <button
              type="button"
              onClick={() => (install.state === "prompt" ? void install.install() : setSteps(true))}
              className="flex min-h-14 w-full items-center justify-between gap-3 py-3 text-left text-lg font-medium"
            >
              {INSTALL_LABEL[install.state]}
              <ChevronRight aria-hidden="true" className="size-5 text-ink-dim" />
            </button>
          )}
        </li>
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
      <IosInstallSheet open={steps} onClose={() => setSteps(false)} />
    </Page>
  );
}
